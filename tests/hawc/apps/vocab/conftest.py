from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from .data import build_ehv_terms, build_toxrefdb_terms


@pytest.fixture(autouse=True)
def clear_cache(settings):
    """Vocabulary browser data is cached; don't leak between tests."""
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "vocab-tests",
        }
    }
    cache.clear()


@pytest.fixture
def ehv(db):
    """A complete EHV hierarchy: system > organ > effect > effect subtype > endpoint name."""
    return build_ehv_terms()


@pytest.fixture
def toxrefdb(db):
    """A complete ToxRefDB hierarchy: system > effect > effect subtype > endpoint name."""
    return build_toxrefdb_terms()


@pytest.fixture
def users(db):
    """An authenticated user and an administrator."""
    return SimpleNamespace(
        user=baker.make("myuser.HAWCUser"),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
    )


@pytest.fixture
def make_client():
    """Factory returning a (optionally api) client logged in as the given user."""

    def factory(user=None, api: bool = False):
        client = APIClient() if api else Client()
        if user:
            client.force_login(user)
        return client

    return factory
