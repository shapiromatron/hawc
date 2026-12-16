from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.test import Client
from django.utils import timezone
from model_bakery import baker
from rest_framework.test import APIClient

from hawc.apps.summary.constants import VisualType

from ..summary.data import build_summary_data, build_visual


@pytest.fixture(autouse=True)
def clear_cache():
    """The diagnostic endpoint is throttled using the cache; don't leak between tests."""
    cache.clear()


@pytest.fixture
def media_root(tmp_path, settings):
    """An empty, temporary media directory."""
    root = tmp_path / "media"
    root.mkdir()
    settings.MEDIA_ROOT = str(root)
    return root


@pytest.fixture
def admin_data(db):
    """An assessment with references, studies, endpoints, risk of bias and visuals, with users."""
    data = build_summary_data()
    data.visual = build_visual(data, VisualType.PRISMA)
    domains = ("example.com", "example.com", "other.org")
    now = timezone.now()
    data.users = [
        baker.make(
            "myuser.HAWCUser",
            email=f"user{i}@{domain}",
            is_active=True,
            date_joined=now - timedelta(days=30 * i),
            last_login=now - timedelta(days=10 * i),
        )
        for i, domain in enumerate(domains)
    ]
    return data


@pytest.fixture
def make_revisions(db):
    """Factory creating one revision per day, for the last n days."""

    def factory(days: int = 30):
        return [
            baker.make("reversion.Revision", date_created=timezone.now() - timedelta(days=i))
            for i in range(days)
        ]

    return factory


@pytest.fixture
def version(db):
    """A reversion version of an assessment, in a revision."""
    assessment = baker.make("assessment.Assessment")
    return baker.make(
        "reversion.Version",
        revision=baker.make("reversion.Revision", comment="Example comment"),
        content_type=ContentType.objects.get_for_model(assessment),
        object_id=str(assessment.id),
    )


@pytest.fixture
def roles(db):
    """An administrator, a staff member who's not an administrator, and a regular user."""
    return SimpleNamespace(
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
        staff=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=False),
        user=baker.make("myuser.HAWCUser", is_staff=False, is_superuser=False),
    )


@pytest.fixture
def make_client():
    """Factory returning a (optionally api/htmx) client logged in as the given user."""

    def factory(user=None, api: bool = False, htmx: bool = False):
        kw = {"headers": {"hx-request": "true"}} if htmx else {}
        client = APIClient() if api else Client(**kw)
        if user:
            client.force_login(user)
        return client

    return factory
