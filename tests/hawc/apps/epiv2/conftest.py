from types import SimpleNamespace

import pytest
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from .data import build_epiv2_data


@pytest.fixture
def epiv2_data(db):
    """A published epi study with a design, chemical, exposure, outcome and data extraction."""
    return build_epiv2_data()


@pytest.fixture
def epiv2_roles(epiv2_data):
    """Users with each role on the assessment, plus an unrelated user and an admin."""
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
    )
    epiv2_data.assessment.project_manager.add(roles.pm)
    epiv2_data.assessment.team_members.add(roles.team)
    epiv2_data.assessment.reviewers.add(roles.reviewer)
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
