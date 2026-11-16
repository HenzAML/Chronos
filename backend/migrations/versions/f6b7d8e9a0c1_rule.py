"""coordinators' own constraints: rule

Revision ID: f6b7d8e9a0c1
Revises: e5a6c7d8f9b0
Create Date: 2026-11-16

"""
from alembic import op
import sqlalchemy as sa

revision = 'f6b7d8e9a0c1'
down_revision = 'e5a6c7d8f9b0'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'rule',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('hard', sa.Boolean(), nullable=False),
        sa.Column('weight', sa.Integer(), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('target', sa.String(20), nullable=False),
        sa.Column('ids', sa.JSON(), nullable=False),
        sa.Column('slot_ids', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint(
            "kind in ('forbid_times', 'only_times', 'different_days', 'no_overlap')",
            name='ck_rule_kind'),
        sa.CheckConstraint(
            "target in ('all', 'course', 'instructor', 'room', 'session_type')",
            name='ck_rule_target'),
    )
    # Supabase's Data API exposes any table in public without this.
    op.execute('ALTER TABLE rule ENABLE ROW LEVEL SECURITY')


def downgrade():
    op.drop_table('rule')
