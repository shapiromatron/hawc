from types import SimpleNamespace

import pytest
from django.test import Client
from model_bakery import baker
from rest_framework.test import APIClient

from hawc.apps.eco import constants, models


@pytest.fixture
def eco_terms(db):
    """A small nested term tree: Parent > Child, plus a second root."""
    parent = models.NestedTerm.add_root(name="Parent")
    child = parent.add_child(name="Child")
    other = models.NestedTerm.add_root(name="Other")
    # reload; treebeard paths of existing nodes shift as new sorted nodes are inserted
    get = models.NestedTerm.objects.get
    return SimpleNamespace(parent=get(pk=parent.pk), child=get(pk=child.pk), other=get(pk=other.pk))


@pytest.fixture
def eco_vocab(db):
    """Controlled vocabulary used by designs and results."""
    V = constants.VocabCategories
    make = lambda category, value, **kw: baker.make(  # noqa: E731
        "eco.Vocab", category=category, value=value, **kw
    )
    measure_parent = make(V.RESPONSE_MEASURETYPE, "Parent measure")
    return SimpleNamespace(
        design_type=make(V.TYPE, "Observational"),
        setting=make(V.SETTING, "Field"),
        habitat=make(V.HABITAT, "Forest"),
        climate=make(V.CLIMATE, "Temperate"),
        ecoregion=make(V.ECOREGION, "Ecoregion A"),
        bio_org=make(V.BIO_ORG, "Population"),
        sig_type=make(V.STATISTICAL, "p-value"),
        sig_na=make(V.STATISTICAL, "Not applicable"),
        variability=make(V.RESPONSE_VARIABILITY, "SD"),
        variability_na=make(V.RESPONSE_VARIABILITY, "Not applicable"),
        measure_parent=measure_parent,
        measure_type=make(V.RESPONSE_MEASURETYPE, "Mean", parent=measure_parent),
    )


@pytest.fixture
def eco_data(eco_terms, eco_vocab):
    """A published eco study with a design, cause, effect and result."""
    assessment = baker.make("assessment.Assessment")
    study = baker.make(
        "study.Study",
        assessment=assessment,
        eco=True,
        published=True,
        short_citation="Foo et al. 2020",
    )
    country = baker.make("epi.Country", code="US", name="United States")
    state = baker.make("eco.State", code="NC", name="North Carolina")
    design = baker.make(
        "eco.Design",
        study=study,
        name="Design 1",
        design=eco_vocab.design_type,
        study_setting=eco_vocab.setting,
        countries=[country],
        states=[state],
        ecoregions=[eco_vocab.ecoregion],
        habitats=[eco_vocab.habitat],
        climates=[eco_vocab.climate],
    )
    cause = baker.make(
        "eco.Cause",
        study=study,
        name="Cause 1",
        term=eco_terms.child,
        biological_organization=eco_vocab.bio_org,
    )
    effect = baker.make(
        "eco.Effect",
        study=study,
        name="Effect 1",
        term=eco_terms.other,
        biological_organization=eco_vocab.bio_org,
    )
    result = baker.make(
        "eco.Result",
        design=design,
        name="Result 1",
        cause=cause,
        effect=effect,
        relationship_direction=constants.ChangeTrajectory.INCREASE,
        statistical_sig_type=eco_vocab.sig_type,
        statistical_sig_value="0.05",
        measure_type=eco_vocab.measure_type,
        variability=eco_vocab.variability,
    )
    return SimpleNamespace(
        assessment=assessment,
        study=study,
        country=country,
        state=state,
        design=design,
        cause=cause,
        effect=effect,
        result=result,
        terms=eco_terms,
        vocab=eco_vocab,
    )


@pytest.fixture
def eco_roles(eco_data):
    """Users with each role on the eco assessment, plus an unrelated user and an admin."""
    make_user = lambda: baker.make("myuser.HAWCUser")  # noqa: E731
    roles = SimpleNamespace(
        pm=make_user(),
        team=make_user(),
        reviewer=make_user(),
        other=make_user(),
        admin=baker.make("myuser.HAWCUser", is_staff=True, is_superuser=True),
    )
    eco_data.assessment.project_manager.add(roles.pm)
    eco_data.assessment.team_members.add(roles.team)
    eco_data.assessment.reviewers.add(roles.reviewer)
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
