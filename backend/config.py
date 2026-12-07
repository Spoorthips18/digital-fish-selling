"""Application settings."""

import os
import secrets
from pathlib import Path


# Set FISH_MARKETPLACE_SECRET_KEY in the environment for a stable secret.
# The generated fallback is secure for local development but changes on restart.
SECRET_KEY = os.environ.get("FISH_MARKETPLACE_SECRET_KEY") or secrets.token_hex(32)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"

# Per-file media limits plus enough request room for multipart form overhead.
MAX_PHOTO_SIZE = 5 * 1024 * 1024
MAX_AUDIO_SIZE = 10 * 1024 * 1024
MAX_CONTENT_LENGTH = 11 * 1024 * 1024
UPLOAD_FOLDER = str(Path(__file__).resolve().parent / "uploads" / "fish")
AUDIO_UPLOAD_FOLDER = str(Path(__file__).resolve().parent / "uploads" / "audio")
FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "http://127.0.0.1:5500")

