"""Isolated settings for Django checks and regression tests only."""
import os
from tempfile import TemporaryDirectory

# Base settings read these during import, even when OAuth and SMTP aren't used.
os.environ.update(
    CODEX="1",
    DEBUG="1",
    SECRET_KEY="test-only",
    CLIENT_ID="unused",
    CLIENT_SECRET="unused",
    EMAIL_HOST="localhost",
    EMAIL_HOST_USER="unused",
    EMAIL_HOST_PASSWORD="unused",
    SITE_DOMAIN="testserver",
)

from .settings import *  # noqa: E402,F403

if DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
    raise RuntimeError("The regression suite requires SQLite.")
DATABASES["default"]["NAME"] = ":memory:"

_test_media = TemporaryDirectory(prefix="jump-test-media-")
MEDIA_ROOT = _test_media.name
_test_documents = TemporaryDirectory(prefix="jump-test-documents-")
ORDER_DOCUMENT_ROOT = _test_documents.name
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
STATICFILES_STORAGE = "django.contrib.staticfiles.storage.StaticFilesStorage"
