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
    # AI wording for the rule check (app/ai.py). Without a key the check still works.
    OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
    OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL") or "anthropic/claude-haiku-5.5"
    # The fixing agent (app/agent.py): needs a model that can call tools.
    OPENROUTER_AGENT_MODEL = (os.environ.get("OPENROUTER_AGENT_MODEL")
                              or "google/gemini-3.8-flash")
    OPENROUTER_URL = (os.environ.get("OPENROUTER_URL")
                      or "https://openrouter.ai/api/v1/chat/completions")
