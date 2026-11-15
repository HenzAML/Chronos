import os


class Config:
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "postgresql://chronos:chronos@localhost:5432/chronos"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Login: access tokens are checked against this Supabase project's public
    # keys. SUPABASE_JWT_SECRET (HS256) replaces that when set: the browser tests.
    SUPABASE_URL = os.environ.get("SUPABASE_URL") or os.environ.get("VITE_SUPABASE_URL")
    SUPABASE_JWT_SECRET = os.environ.get("SUPABASE_JWT_SECRET")
