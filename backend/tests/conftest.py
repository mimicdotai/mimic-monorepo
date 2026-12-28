import os

# Settings need these to exist; the values are never used to reach a real service.
for name in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "JWT_SECRET_KEY", "TOKEN_ENCRYPTION_KEY"):
    os.environ.setdefault(name, "test-value")
# Words are asked of the stand-in for Wiktionary each test brings, not of a database.
os.environ.setdefault("LOCAL_WIKTIONARY", "false")
