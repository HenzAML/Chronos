"""course edits by instructors wait for a coordinator: course_change_request

Revision ID: e5a6c7d8f9b0
Revises: d4f5b6c7e8a9
Create Date: 2026-11-16

"""
from alembic import op
import sqlalchemy as sa

revision = 'e5a6c7d8f9b0'
down_revision = 'd4f5b6c7e8a9'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'course_change_request',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('course_id', sa.Integer(),
                  sa.ForeignKey('course.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.Integer(),
                  sa.ForeignKey('app_user.id', ondelete='CASCADE'), nullable=False),
        sa.Column('changes', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='pending'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column('decided_at', sa.DateTime(timezone=True)),
        sa.Column('decided_by_id', sa.Integer(),
                  sa.ForeignKey('app_user.id', ondelete='SET NULL')),
        sa.CheckConstraint("status in ('pending', 'approved', 'rejected')",
                           name='ck_course_change_request_status'),
    )
    # Supabase's Data API exposes any table in public without this.
    op.execute('ALTER TABLE course_change_request ENABLE ROW LEVEL SECURITY')


def downgrade():
    op.drop_table('course_change_request')
