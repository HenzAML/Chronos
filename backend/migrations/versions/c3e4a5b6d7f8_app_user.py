"""accounts: app_user (role, link to an instructor record)

Revision ID: c3e4a5b6d7f8
Revises: b2d3f4a5c6e7
Create Date: 2026-11-16

"""
from alembic import op
import sqlalchemy as sa

revision = 'c3e4a5b6d7f8'
down_revision = 'b2d3f4a5c6e7'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'app_user',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('auth_id', sa.String(64), nullable=False, unique=True),
        sa.Column('email', sa.String(200), nullable=False),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('phone', sa.String(50)),
        sa.Column('role', sa.String(20), nullable=False, server_default='instructor'),
        sa.Column('instructor_id', sa.Integer(),
                  sa.ForeignKey('instructor.id', ondelete='SET NULL'), unique=True),
        sa.Column('claim_instructor_id', sa.Integer(),
                  sa.ForeignKey('instructor.id', ondelete='SET NULL')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint("role in ('instructor', 'coordinator')", name='ck_app_user_role'),
    )
    # Supabase's Data API exposes any table in public without this.
    op.execute('ALTER TABLE app_user ENABLE ROW LEVEL SECURITY')


def downgrade():
    op.drop_table('app_user')
