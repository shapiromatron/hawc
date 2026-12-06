from types import SimpleNamespace

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from .data import build_udf_data


@pytest.fixture(autouse=True)
def clear_cache():
    """Model bindings and tag forms are cached; don't leak between tests."""
    cache.clear()
    yield
    # content types created lazily within a test are rolled back, but remain cached
    ContentType.objects.clear_cache()


@pytest.fixture
def udf_data(db):
    """A published study and tagged reference, with a form bound to a tag and to studies."""
    return build_udf_data()


@pytest.fixture
def udf_roles(udf_data):
    """Users with each role on the assessment, plus an unrelated user and an admin.

    The form creator and editor are also exposed, since they are distinct from assessment roles.
    """
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
        creator=udf_data.creator,
        editor=udf_data.editor,
    )
    udf_data.assessment.project_manager.add(roles.pm)
    udf_data.assessment.team_members.add(roles.team)
    udf_data.assessment.reviewers.add(roles.reviewer)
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
