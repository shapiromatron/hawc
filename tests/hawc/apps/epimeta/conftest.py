from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from hawc.apps.epimeta import serializers  # noqa: F401

from .data import build_epimeta_data


@pytest.fixture(autouse=True)
def clear_cache():
    """Serialized meta-results are cached; don't leak between tests."""
    cache.clear()


@pytest.fixture
def meta_data(db):
    """A published epi meta-analysis study with a protocol, result and single results."""
    return build_epimeta_data()


@pytest.fixture
def meta_roles(meta_data):
    """Users with each role on the meta-analysis assessment, plus an unrelated user and an admin."""
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
    )
    meta_data.assessment.project_manager.add(roles.pm)
    meta_data.assessment.team_members.add(roles.team)
    meta_data.assessment.reviewers.add(roles.reviewer)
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
