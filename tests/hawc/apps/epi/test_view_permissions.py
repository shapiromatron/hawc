import pytest
from django.apps import apps
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from hawc.apps.epi import models

from . import views_data as fd

VIEW_ROLES = ["admin", "pm", "team", "reviewer"]
EDIT_ROLES = ["admin", "pm", "team"]
NO_VIEW_ROLES = [None, "other"]
NO_EDIT_ROLES = [None, "other", "reviewer"]


def snapshot() -> dict:
    """Counts of all epi objects, and the latest modification time if the model tracks it."""
    state = {}
    for model in apps.get_app_config("epi").get_models():
        qs = model.objects.all()
        tracked = any(f.name == "last_updated" for f in model._meta.get_fields())
        latest = qs.latest("last_updated").last_updated if tracked and qs.exists() else None
        state[model.__name__] = (qs.count(), latest)
    return state


def result_rows(d):
    return [
        fd.group_result_row(group, id=gr.id)
        for group, gr in zip((d.group_1, d.group_2), d.group_results, strict=True)
    ]


# (url name, function returning the url argument); view-only endpoints
VIEW_ENDPOINTS = {
    "heatmap_study_design": ("epi:heatmap_study_design", lambda d: d.assessment.id),
    "heatmap_results": ("epi:heatmap_results", lambda d: d.assessment.id),
    "outcome_list": ("epi:outcome_list", lambda d: d.assessment.id),
    "sp_detail": ("epi:sp_detail", lambda d: d.study_population.id),
    "exp_detail": ("epi:exp_detail", lambda d: d.exposure.id),
    "outcome_detail": ("epi:outcome_detail", lambda d: d.outcome.id),
    "result_detail": ("epi:result_detail", lambda d: d.result.id),
    "cs_detail": ("epi:cs_detail", lambda d: d.comparison_set.id),
    "g_detail": ("epi:g_detail", lambda d: d.group_1.id),
}

# endpoints which require editing permissions; payload is used for a POST
EDIT_ENDPOINTS = {
    "studycriteria_create": (
        "epi:studycriteria_create",
        lambda d: d.assessment.id,
        lambda d: fd.criteria_data(),
    ),
    "adjustmentfactor_create": (
        "epi:adjustmentfactor_create",
        lambda d: d.assessment.id,
        lambda d: fd.adjustment_factor_data(),
    ),
    "sp_create": ("epi:sp_create", lambda d: d.study.id, fd.study_population_data),
    "sp_copy": (
        "epi:sp_copy",
        lambda d: d.study.id,
        lambda d: {"selector": d.study_population.id},
    ),
    "sp_update": ("epi:sp_update", lambda d: d.study_population.id, fd.study_population_data),
    "exp_create": ("epi:exp_create", lambda d: d.study_population.id, fd.exposure_data),
    "exp_copy": (
        "epi:exp_copy",
        lambda d: d.study_population.id,
        lambda d: {"selector": d.exposure.id},
    ),
    "exp_update": ("epi:exp_update", lambda d: d.exposure.id, fd.exposure_data),
    "outcome_create": ("epi:outcome_create", lambda d: d.study_population.id, fd.outcome_data),
    "outcome_copy": (
        "epi:outcome_copy",
        lambda d: d.study_population.id,
        lambda d: {"selector": d.outcome.id},
    ),
    "outcome_update": ("epi:outcome_update", lambda d: d.outcome.id, fd.outcome_data),
    "result_create": ("epi:result_create", lambda d: d.outcome.id, fd.result_data),
    "result_copy": (
        "epi:result_copy",
        lambda d: d.outcome.id,
        lambda d: {"selector": d.result.id},
    ),
    "result_update": (
        "epi:result_update",
        lambda d: d.result.id,
        lambda d: fd.result_data(d, rows=result_rows(d), initial=2),
    ),
    "cs_create": ("epi:cs_create", lambda d: d.study_population.id, fd.comparison_set_data),
    "cs_copy": (
        "epi:cs_copy",
        lambda d: d.study_population.id,
        lambda d: {"selector": d.comparison_set.id},
    ),
    "cs_outcome_create": (
        "epi:cs_outcome_create",
        lambda d: d.outcome.id,
        fd.comparison_set_data,
    ),
    "cs_outcome_copy": (
        "epi:cs_outcome_copy",
        lambda d: d.outcome.id,
        lambda d: {"selector": d.outcome_set.id},
    ),
    "cs_update": (
        "epi:cs_update",
        lambda d: d.comparison_set.id,
        lambda d: fd.comparison_set_data(
            d,
            rows=[fd.group_row(id=d.group_1.id, name="Low"), fd.group_row(id=d.group_2.id)],
            initial=2,
        ),
    ),
    "g_update": ("epi:g_update", lambda d: d.group_1.id, fd.group_update_data),
}

DELETE_ENDPOINTS = {
    "sp_delete": ("epi:sp_delete", lambda d: d.study_population.id, models.StudyPopulation),
    "exp_delete": ("epi:exp_delete", lambda d: d.exposure.id, models.Exposure),
    "outcome_delete": ("epi:outcome_delete", lambda d: d.outcome.id, models.Outcome),
    "result_delete": ("epi:result_delete", lambda d: d.result.id, models.Result),
    "cs_delete": ("epi:cs_delete", lambda d: d.comparison_set.id, models.ComparisonSet),
}


@pytest.fixture
def d(epi_data):
    # a comparison set on the outcome is required to test copying
    epi_data.outcome_set = baker.make(
        "epi.ComparisonSet",
        study_population=None,
        outcome=epi_data.outcome,
        name="Outcome set",
        exposure=epi_data.exposure,
    )
    return epi_data


def get_role(roles, role):
    return getattr(roles, role) if role else None


@pytest.mark.django_db
class TestViewPermissions:
    @pytest.mark.parametrize("key", list(VIEW_ENDPOINTS))
    @pytest.mark.parametrize("role", VIEW_ROLES)
    def test_success(self, d, epi_roles, make_client, key, role):
        name, arg = VIEW_ENDPOINTS[key]
        client = make_client(get_role(epi_roles, role))
        assert client.get(reverse(name, args=(arg(d),))).status_code == 200

    @pytest.mark.parametrize("key", list(VIEW_ENDPOINTS))
    @pytest.mark.parametrize("role", NO_VIEW_ROLES)
    def test_failure(self, d, epi_roles, make_client, key, role):
        name, arg = VIEW_ENDPOINTS[key]
        client = make_client(get_role(epi_roles, role))
        assert client.get(reverse(name, args=(arg(d),))).status_code == 403

    @pytest.mark.parametrize("key", list(VIEW_ENDPOINTS))
    def test_public_assessment(self, d, make_client, key):
        name, arg = VIEW_ENDPOINTS[key]
        url = reverse(name, args=(arg(d),))
        assert make_client().get(url).status_code == 403
        d.assessment.public_on = timezone.now()
        d.assessment.save()
        assert make_client().get(url).status_code == 200


@pytest.mark.django_db
class TestEditPermissions:
    @pytest.mark.parametrize("key", list(EDIT_ENDPOINTS))
    @pytest.mark.parametrize("role", EDIT_ROLES)
    def test_success(self, d, epi_roles, make_client, key, role):
        name, arg, payload = EDIT_ENDPOINTS[key]
        client = make_client(get_role(epi_roles, role))
        url = reverse(name, args=(arg(d),))
        assert client.get(url).status_code == 200
        resp = client.post(url, payload(d))
        assert resp.status_code == 302

    @pytest.mark.parametrize("key", list(EDIT_ENDPOINTS))
    @pytest.mark.parametrize("role", NO_EDIT_ROLES)
    def test_failure(self, d, epi_roles, make_client, key, role):
        name, arg, payload = EDIT_ENDPOINTS[key]
        client = make_client(get_role(epi_roles, role))
        url = reverse(name, args=(arg(d),))
        before = snapshot()
        assert client.get(url).status_code == 403
        assert client.post(url, payload(d)).status_code == 403
        assert snapshot() == before

    @pytest.mark.parametrize("key", list(DELETE_ENDPOINTS))
    @pytest.mark.parametrize("role", EDIT_ROLES)
    def test_delete_success(self, d, epi_roles, make_client, key, role):
        name, arg, model = DELETE_ENDPOINTS[key]
        client = make_client(get_role(epi_roles, role))
        url = reverse(name, args=(arg(d),))
        assert client.get(url).status_code == 200
        assert client.post(url).status_code == 302
        assert not model.objects.filter(id=arg(d)).exists()

    @pytest.mark.parametrize("key", list(DELETE_ENDPOINTS))
    @pytest.mark.parametrize("role", NO_EDIT_ROLES)
    def test_delete_failure(self, d, epi_roles, make_client, key, role):
        name, arg, model = DELETE_ENDPOINTS[key]
        client = make_client(get_role(epi_roles, role))
        url = reverse(name, args=(arg(d),))
        before = snapshot()
        assert client.get(url).status_code == 403
        assert client.post(url).status_code == 403
        assert snapshot() == before
        assert model.objects.filter(id=arg(d)).exists()

    @pytest.mark.parametrize("key", list(EDIT_ENDPOINTS))
    def test_public_assessment(self, d, epi_roles, make_client, key):
        # being public only grants view access
        name, arg, payload = EDIT_ENDPOINTS[key]
        url = reverse(name, args=(arg(d),))
        d.assessment.public_on = timezone.now()
        d.assessment.save()
        for user in (None, epi_roles.other):
            client = make_client(user)
            assert client.get(url).status_code == 403
            assert client.post(url, payload(d)).status_code == 403


@pytest.mark.django_db
class TestLockedPermissions:
    # study editability and assessment editability restrict editing
    ENDPOINTS = ["sp_create", "exp_update", "outcome_create", "result_update", "g_update"]

    @pytest.mark.parametrize("key", ENDPOINTS)
    def test_locked_study(self, d, epi_roles, make_client, key):
        name, arg, payload = EDIT_ENDPOINTS[key]
        url = reverse(name, args=(arg(d),))
        d.study.editable = False
        d.study.save()
        # team members cannot edit a locked study; project managers can
        assert make_client(epi_roles.team).get(url).status_code == 403
        assert make_client(epi_roles.team).post(url, payload(d)).status_code == 403
        assert make_client(epi_roles.pm).get(url).status_code == 200
        assert make_client(epi_roles.pm).post(url, payload(d)).status_code == 302

    @pytest.mark.parametrize("key", ENDPOINTS)
    def test_locked_assessment(self, d, epi_roles, make_client, key):
        name, arg, _ = EDIT_ENDPOINTS[key]
        url = reverse(name, args=(arg(d),))
        d.assessment.editable = False
        d.assessment.save()
        for user in (epi_roles.team, epi_roles.pm):
            assert make_client(user).get(url).status_code == 403
        # superusers can still edit
        assert make_client(epi_roles.admin).get(url).status_code == 200

    def test_locked_study_delete(self, d, epi_roles, make_client):
        url = reverse("epi:sp_delete", args=(d.study_population.id,))
        d.study.editable = False
        d.study.save()
        assert make_client(epi_roles.team).post(url).status_code == 403
        assert models.StudyPopulation.objects.filter(id=d.study_population.id).exists()
        assert make_client(epi_roles.pm).post(url).status_code == 302


@pytest.mark.django_db
class TestNotFound:
    @pytest.mark.parametrize(
        "name",
        [v[0] for v in VIEW_ENDPOINTS.values()]
        + [v[0] for v in EDIT_ENDPOINTS.values()]
        + [v[0] for v in DELETE_ENDPOINTS.values()],
    )
    def test_missing(self, epi_roles, make_client, name):
        url = reverse(name, args=(999999999,))
        assert make_client(epi_roles.admin).get(url).status_code == 404
