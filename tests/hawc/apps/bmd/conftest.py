from types import SimpleNamespace

import pytest
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from hawc.apps.bmd import constants, models


@pytest.fixture
def bmd_data(db):
    """An assessment with dichotomous and continuous endpoints, ready for BMD modeling."""
    assessment = baker.make("assessment.Assessment")
    study = baker.make("study.Study", assessment=assessment, bioassay=True, published=True)
    experiment = baker.make("animal.Experiment", study=study, name="Experiment 1")
    dose_units = baker.make("assessment.DoseUnits", name="mg/kg-d")
    regime = baker.make("animal.DosingRegime")
    animal_group = baker.make(
        "animal.AnimalGroup", experiment=experiment, name="Group 1", dosing_regime=regime
    )
    regime.dosed_animals = animal_group
    regime.save()
    for i, dose in enumerate([0, 1, 10, 100, 1000]):
        baker.make(
            "animal.DoseGroup",
            dose_regime=regime,
            dose_units=dose_units,
            dose_group_id=i,
            dose=dose,
        )

    kw = dict(assessment=assessment, animal_group=animal_group)
    dichotomous = baker.make("animal.Endpoint", name="Dichotomous", data_type="D", **kw)
    for i, (n, inc) in enumerate([(14, 1), (14, 1), (12, 3), (13, 2), (8, 7)]):
        baker.make(
            "animal.EndpointGroup", endpoint=dichotomous, dose_group_id=i, n=n, incidence=inc
        )

    continuous = baker.make("animal.Endpoint", name="Continuous", data_type="C", **kw)
    for i, (n, resp, var) in enumerate(
        [(10, 5.0, 1.0), (10, 5.5, 1.1), (10, 7.0, 1.2), (10, 9.5, 1.3), (10, 14.0, 1.5)]
    ):
        baker.make(
            "animal.EndpointGroup",
            endpoint=continuous,
            dose_group_id=i,
            n=n,
            response=resp,
            variance=var,
        )

    percent_diff = baker.make("animal.Endpoint", name="Percent diff", data_type="P", **kw)
    for i in range(5):
        baker.make(
            "animal.EndpointGroup", endpoint=percent_diff, dose_group_id=i, n=10, response=1.0
        )
    return SimpleNamespace(
        assessment=assessment,
        study=study,
        dose_units=dose_units,
        dichotomous=dichotomous,
        continuous=continuous,
        percent_diff=percent_diff,
    )


@pytest.fixture
def bmd_sessions(bmd_data):
    """Unexecuted current-version sessions plus a legacy BMDS2 session."""
    return SimpleNamespace(
        dichotomous=models.Session.create_new(bmd_data.dichotomous),
        continuous=models.Session.create_new(bmd_data.continuous),
        legacy=baker.make(
            "bmd.Session",
            endpoint=bmd_data.dichotomous,
            dose_units=bmd_data.dose_units,
            version="BMDS270",
            inputs={"version": 1},
            outputs={"models": []},
            selected={"version": 1},
            active=True,
        ),
    )


@pytest.fixture
def bmd_executed(bmd_sessions):
    """Dichotomous session that has been executed with pybmds."""
    session = bmd_sessions.dichotomous
    session.execute()
    return session


@pytest.fixture
def bmd_roles(bmd_data):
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
def make_client():
    def factory(user=None, api: bool = False):
        client = APIClient() if api else Client()
        if user:
            client.force_login(user)
        return client

    return factory


@pytest.fixture
def default_inputs(bmd_data):
    return constants.BmdInputSettings.create_default(bmd_data.continuous).model_dump()
