from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from hawc.apps.bmd.models import Session

from .data import build_bmd_data


@pytest.fixture(autouse=True)
def clear_cache():
    """Serialized endpoints are cached; don't leak between tests."""
    cache.clear()


@pytest.fixture
def bmd_data(db):
    """A bioassay study with continuous and dichotomous endpoints that can be modeled."""
    return build_bmd_data()


@pytest.fixture
def bmd_roles(bmd_data):
    """Users with each role on the assessment, plus an unrelated user and an admin."""
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
    )
    bmd_data.assessment.project_manager.add(roles.pm)
    bmd_data.assessment.team_members.add(roles.team)
    bmd_data.assessment.reviewers.add(roles.reviewer)
    return roles


@pytest.fixture
def session(bmd_data):
    """A BMDS session for a continuous endpoint which has not been executed."""
    return Session.create_new(bmd_data.continuous)


@pytest.fixture
def executed(bmd_data):
    """An executed BMDS session for a continuous endpoint; BMDS runs in under a second."""
    session = Session.create_new(bmd_data.continuous)
    session.execute()
    return session


@pytest.fixture
def legacy_session(bmd_data):
    """A session created using a legacy version of BMDS (version 2)."""
    return baker.make(
        "bmd.Session",
        endpoint=bmd_data.continuous,
        dose_units=bmd_data.dose_units,
        version="BMDS270",
        inputs={"version": 1},
        outputs={},
        errors={},
        selected={"version": 1},
        active=True,
        date_executed=None,
    )


@pytest.fixture
def celery_eager():
    """Run celery tasks inline, so that executing BMDS sessions doesn't require a broker."""
    from hawc.main.celery import app

    keys = ("task_always_eager", "task_eager_propagates")
    original = {key: app.conf.get(key) for key in keys}
    app.conf.update(task_always_eager=True, task_eager_propagates=True)
    yield
    app.conf.update(original)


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
