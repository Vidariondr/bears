from pathlib import Path

import pytest
from dotenv import dotenv_values

from bears.config import settings

REPO = Path(__file__).parents[4]


@pytest.fixture(autouse=True)
def _settings_from_dotenv(monkeypatch):
    """The keys as the deployment passes them (docker-compose.yml maps `.env`'s unprefixed
    ACOUSTID_API_KEY and APP_CONTACT); a BEARS_-prefixed setting wins."""
    env = dotenv_values(REPO / ".env")
    if not settings.acoustid_api_key:
        monkeypatch.setattr(settings, "acoustid_api_key", env.get("ACOUSTID_API_KEY") or "")
    if not settings.app_contact:
        monkeypatch.setattr(settings, "app_contact", env.get("APP_CONTACT") or "")
