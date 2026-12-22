"""Chronos's own sign-in for installs without Supabase: local_account

Revision ID: a7c8e9f0b1d2
Revises: f6b7d8e9a0c1
Create Date: 2026-12-23

"""
from alembic import op
import sqlalchemy as sa

revision = 'a7c8e9f0b1d2'
down_revision = 'f6b7d8e9a0c1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'local_account',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('email', sa.String(200), nullable=False, unique=True),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('user_metadata', sa.JSON(), nullable=False),
    )
    # Supabase's Data API exposes any table in public without this.
    op.execute('ALTER TABLE local_account ENABLE ROW LEVEL SECURITY')


def downgrade():
    op.drop_table('local_account')
