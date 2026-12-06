from types import SimpleNamespace

import pytest
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from .data import build_epi_data


@pytest.fixture
def epi_data(db):
    """A published epi study with a study population, exposure, outcome, groups and a result."""
    return build_epi_data()


@pytest.fixture
def epi_roles(epi_data):
    """Users with each role on the assessment, plus an unrelated user and an admin."""
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
    )
    epi_data.assessment.project_manager.add(roles.pm)
    epi_data.assessment.team_members.add(roles.team)
    epi_data.assessment.reviewers.add(roles.reviewer)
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
