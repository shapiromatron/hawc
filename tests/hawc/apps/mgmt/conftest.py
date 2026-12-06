from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from .data import build_mgmt_data


@pytest.fixture(autouse=True)
def clear_cache():
    """Analytics are cached; don't leak between tests."""
    cache.clear()


@pytest.fixture
def mgmt_data(db):
    """An assessment with two studies, each with project management tasks."""
    return build_mgmt_data()


@pytest.fixture
def mgmt_roles(mgmt_data):
    """Users with each role on the assessment, plus an unrelated user and an admin."""
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
        owner=mgmt_data.owner,
    )
    mgmt_data.assessment.project_manager.add(roles.pm)
    mgmt_data.assessment.team_members.add(roles.team)
    mgmt_data.assessment.reviewers.add(roles.reviewer)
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
