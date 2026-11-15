"""enable row level security on every table

On Supabase the Data API lets anyone with the public key read and write tables
in `public` unless row level security is on. The app connects as the table
owner, which bypasses it, so nothing changes for Chronos (or for plain Postgres).

Revision ID: b2d3f4a5c6e7
Revises: a1c2e3f4b5d6
"""
from alembic import op

revision = "b2d3f4a5c6e7"
down_revision = "a1c2e3f4b5d6"
branch_labels = None
depends_on = None


# shortcut: covers tables that exist at this revision; a migration that adds a
# table must enable row level security on it too.
def _set(action):
    op.execute(f"""
        DO $$ DECLARE t text; BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I {action} ROW LEVEL SECURITY', t);
          END LOOP;
        END $$""")


def upgrade():
    _set("ENABLE")


def downgrade():
    _set("DISABLE")
