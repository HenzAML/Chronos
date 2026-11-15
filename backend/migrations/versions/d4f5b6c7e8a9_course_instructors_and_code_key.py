"""several instructors per course, preferences per course, one course per code

- course_instructor replaces course.instructor_id and carries the preferences
  that used to sit on instructor (each instructor's values are copied to every
  course they teach).
- unique index on the normalised course code (CSC499 = csc-499).

Revision ID: d4f5b6c7e8a9
Revises: c3e4a5b6d7f8
Create Date: 2026-11-16

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'd4f5b6c7e8a9'
down_revision = 'c3e4a5b6d7f8'
branch_labels = None
depends_on = None

CODE_KEY = "upper(regexp_replace(code, '[^A-Za-z0-9]', '', 'g'))"


def upgrade():
    clashes = op.get_bind().execute(sa.text(
        f"SELECT string_agg(code, ', ') FROM course GROUP BY {CODE_KEY} HAVING count(*) > 1"
    )).scalars().all()
    if clashes:
        raise RuntimeError(
            "These courses have the same code in different spellings. Rename or delete "
            "one of each pair, then run the upgrade again: " + "; ".join(clashes))

    op.create_table(
        'course_instructor',
        sa.Column('course_id', sa.Integer(),
                  sa.ForeignKey('course.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('instructor_id', sa.Integer(),
                  sa.ForeignKey('instructor.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('prefer_morning', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('preferred_days', postgresql.ARRAY(sa.Integer()), nullable=False,
                  server_default='{}'),
    )
    op.execute('ALTER TABLE course_instructor ENABLE ROW LEVEL SECURITY')
    op.execute("""
        INSERT INTO course_instructor (course_id, instructor_id, prefer_morning, preferred_days)
        SELECT c.id, i.id, i.prefer_morning, i.preferred_days
        FROM course c JOIN instructor i ON i.id = c.instructor_id""")
    op.drop_column('course', 'instructor_id')
    op.drop_column('instructor', 'prefer_morning')
    op.drop_column('instructor', 'preferred_days')
    op.create_index('uq_course_code_key', 'course', [sa.text(CODE_KEY)], unique=True)


def downgrade():
    """Lossy: keeps one instructor per course (lowest id) and that instructor's
    preferences from one of their courses. A course with no instructor is deleted."""
    op.drop_index('uq_course_code_key', table_name='course')
    op.add_column('instructor', sa.Column('prefer_morning', sa.Boolean(), nullable=False,
                                          server_default='false'))
    op.add_column('instructor', sa.Column('preferred_days', postgresql.ARRAY(sa.Integer()),
                                          nullable=False, server_default='{}'))
    op.add_column('course', sa.Column('instructor_id', sa.Integer(),
                                      sa.ForeignKey('instructor.id', ondelete='RESTRICT')))
    op.execute("""
        UPDATE instructor i SET prefer_morning = l.prefer_morning,
                                preferred_days = l.preferred_days
        FROM (SELECT DISTINCT ON (instructor_id) * FROM course_instructor
              ORDER BY instructor_id, course_id) l
        WHERE l.instructor_id = i.id""")
    op.execute("""
        UPDATE course c SET instructor_id = (
            SELECT min(instructor_id) FROM course_instructor WHERE course_id = c.id)""")
    op.execute("DELETE FROM course WHERE instructor_id IS NULL")
    op.alter_column('course', 'instructor_id', nullable=False)
    op.drop_table('course_instructor')
