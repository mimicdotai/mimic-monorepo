import os

# Settings need these to exist; the values are never used to reach a real service.
for name in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "JWT_SECRET_KEY", "TOKEN_ENCRYPTION_KEY"):
    os.environ.setdefault(name, "test-value")
