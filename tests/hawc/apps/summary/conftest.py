from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from hawc.apps.assessment.models import DatasetRevision

from .data import build_summary_data, build_visual


@pytest.fixture(autouse=True)
def clear_cache():
    """Summary table data is cached; don't leak between tests."""
    cache.clear()


@pytest.fixture(autouse=True)
def storage(tmp_path, settings, monkeypatch):
    """Write uploaded files (images, datasets) to a temporary directory."""
    settings.MEDIA_ROOT = str(tmp_path / "media")
    monkeypatch.setattr(DatasetRevision.data.field.storage, "location", str(tmp_path / "private"))


@pytest.fixture
def summary_data(db):
    """A published bioassay study with risk of bias and literature, and a summary table."""
    return build_summary_data()


@pytest.fixture
def make_visual(summary_data):
    """Factory returning a saved, valid visual of a given type."""

    def factory(visual_type, **kw):
        return build_visual(summary_data, visual_type, **kw)

    return factory


@pytest.fixture
def summary_roles(summary_data):
    """Users with each role on the assessment, plus an unrelated user and an admin."""
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
    )
    summary_data.assessment.project_manager.add(roles.pm)
    summary_data.assessment.team_members.add(roles.team)
    summary_data.assessment.reviewers.add(roles.reviewer)
    return roles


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
