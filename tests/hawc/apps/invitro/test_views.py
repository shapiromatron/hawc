import pytest
from django.urls import reverse
from model_bakery import baker
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.invitro import constants, models

from .data import build_invitro_data


def chemical_data(**kw) -> dict:
    data = {
        "name": "Chemical 2",
        "cas": "50-00-0",
        "cas_notes": "notes",
        "source": "Sigma",
        "purity": ">98%",
        "dilution_storage_notes": "stored",
    }
    return data | kw


def cell_type_data(**kw) -> dict:
    data = {
        "species": "mouse",
        "strain": "C57BL/6",
        "sex": constants.Sex.M,
        "cell_type": "hepatocyte",
        "culture_type": constants.CultureType.PC,
        "tissue": "liver",
        "source": "isolated",
    }
    return data | kw


def experiment_data(iv_data, **kw) -> dict:
    data = {
        "name": "Experiment 2",
        "cell_type": iv_data.cell_type.id,
        "transfection": "none",
        "metabolic_activation": constants.MetabolicActivation.NA,
        "serum": "5% FBS",
        "positive_control": "E2",
        "negative_control": "-",
        "vehicle_control": "DMSO",
        "dose_units": iv_data.dose_units.id,
    }
    return data | kw


def group_data(index: int, dose, **kw) -> dict:
    data = {
        "dose": dose,
        "n": 5,
        "response": 10,
        "variance": 1,
        "difference_control": constants.DifferenceControl.NC,
        "significant_control": constants.Significance.NR,
        "cytotoxicity_observed": "",
        "precipitation_observed": "",
    }
    return {f"form-{index}-{key}": value for key, value in (data | kw).items()}


def management(prefix: str, total: int, initial: int = 0) -> dict:
    return {
        f"{prefix}-TOTAL_FORMS": total,
        f"{prefix}-INITIAL_FORMS": initial,
        f"{prefix}-MIN_NUM_FORMS": 0,
        f"{prefix}-MAX_NUM_FORMS": 1000,
    }


def endpoint_data(iv_data, doses=(0, 10, 100), **kw) -> dict:
    data = {
        "name": "Endpoint 2",
        "chemical": iv_data.chemical.id,
        "category": iv_data.category.id,
        "assay_type": "ELISA",
        "short_description": "description",
        "effect": "viability",
        "data_type": constants.DataType.CONTINUOUS,
        "variance_type": constants.VarianceType.SD,
        "response_units": "%",
        "observation_time_units": constants.ObservationTimeUnits.HR,
        "NOEL": -999,
        "LOEL": -999,
        "monotonicity": constants.Monotonicity.NR,
        "overall_pattern": constants.OverallPattern.NA,
        "trend_test": constants.TrendTestResult.NR,
        "additional_fields": "{}",
        "effects": [iv_data.effect_tag.id],
    }
    data |= management("form", len(doses))
    for idx, dose in enumerate(doses):
        data |= group_data(idx, dose)
    return data | kw


def existing_group_data(iv_data, overrides: dict | None = None) -> dict:
    """Formset POST data re-submitting the existing dose-groups; overrides keyed by index."""
    overrides = overrides or {}
    data = management("form", len(iv_data.groups), len(iv_data.groups))
    for idx, group in enumerate(iv_data.groups):
        values = {
            "id": group.id,
            "n": group.n,
            "response": group.response,
            "variance": group.variance,
            "difference_control": group.difference_control,
            "significant_control": group.significant_control,
        } | overrides.get(idx, {})
        data |= group_data(idx, values.pop("dose", group.dose), **values)
    return data


@pytest.mark.django_db
class TestChildCrud:
    """Experiments, chemicals and cell types are simple children of a study."""

    @pytest.fixture(params=["experiment", "chemical", "celltype"])
    def case(self, request, iv_data):
        return {
            "experiment": (
                "experiment",
                iv_data.experiment,
                models.IVExperiment,
                experiment_data(iv_data, name="Created"),
                experiment_data(iv_data, name="Updated"),
            ),
            "chemical": (
                "chemical",
                iv_data.chemical,
                models.IVChemical,
                chemical_data(name="Created"),
                chemical_data(name="Updated"),
            ),
            "celltype": (
                "celltype",
                iv_data.cell_type,
                models.IVCellType,
                cell_type_data(cell_type="Created"),
                cell_type_data(cell_type="Updated"),
            ),
        }[request.param]

    def test_create(self, iv_data, iv_roles, make_client, case):
        name, _, model, create, _ = case
        url = reverse(f"invitro:{name}_create", args=(iv_data.study.id,))
        client = make_client(iv_roles.team)
        assert client.get(url).status_code == 200
        n = model.objects.count()
        resp = client.post(url, data=create)
        assert resp.status_code == 302
        assert model.objects.count() == n + 1
        assert model.objects.latest("id").study == iv_data.study

    def test_create_invalid(self, iv_data, iv_roles, make_client, case):
        name, _, model, _, _ = case
        url = reverse(f"invitro:{name}_create", args=(iv_data.study.id,))
        n = model.objects.count()
        resp = make_client(iv_roles.team).post(url, data={})
        assert resp.status_code == 200
        assert resp.context["form"].errors
        assert model.objects.count() == n

    def test_detail(self, iv_data, iv_roles, make_client, case):
        name, obj, _, _, _ = case
        url = reverse(f"invitro:{name}_detail", args=(obj.id,))
        resp = make_client(iv_roles.reviewer).get(url)
        assert resp.status_code == 200
        assert resp.context["object"] == obj

    def test_update(self, iv_data, iv_roles, make_client, case):
        name, obj, _, _, update = case
        url = reverse(f"invitro:{name}_update", args=(obj.id,))
        client = make_client(iv_roles.team)
        assert client.get(url).status_code == 200
        resp = client.post(url, data=update)
        assert resp.status_code == 302
        assert resp.url == obj.get_absolute_url()
        before = str(obj)
        obj.refresh_from_db()
        assert str(obj) != before

    def test_update_invalid(self, iv_data, iv_roles, make_client, case):
        name, obj, _, _, _ = case
        url = reverse(f"invitro:{name}_update", args=(obj.id,))
        resp = make_client(iv_roles.team).post(url, data={})
        assert resp.status_code == 200
        assert resp.context["form"].errors

    def test_delete(self, iv_data, iv_roles, make_client, case):
        name, obj, model, _, _ = case
        url = reverse(f"invitro:{name}_delete", args=(obj.id,))
        client = make_client(iv_roles.team)
        assert client.get(url).status_code == 200
        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == iv_data.study.get_absolute_url()
        assert not model.objects.filter(id=obj.id).exists()


@pytest.mark.django_db
class TestEndpointCategoryUpdate:
    def test_get(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpointcategory_update", args=(iv_data.assessment.id,))
        resp = make_client(iv_roles.pm).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "invitro/ivendpointecategory_form.html")
        assert resp.context["breadcrumbs"][-1].name == "Update in-vitro endpoint categories"


@pytest.mark.django_db
class TestEndpointCreate:
    def test_get(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpoint_create", args=(iv_data.experiment.id,))
        resp = make_client(iv_roles.team).get(url)
        assert resp.status_code == 200
        assert len(resp.context["formset"].forms) == 1
        assert resp.context["form"].instance.assessment == iv_data.assessment

    def test_post(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpoint_create", args=(iv_data.experiment.id,))
        resp = make_client(iv_roles.team).post(url, data=endpoint_data(iv_data))
        assert resp.status_code == 302
        endpoint = models.IVEndpoint.objects.get(name="Endpoint 2")
        assert resp.url == endpoint.get_absolute_url()
        assert endpoint.assessment == iv_data.assessment
        assert endpoint.experiment == iv_data.experiment
        pairs = [(g.dose_group_id, g.dose) for g in endpoint.groups.all()]
        assert pairs == [(0, 0.0), (1, 10.0), (2, 100.0)]

    def test_post_skips_unused_extra_forms(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpoint_create", args=(iv_data.experiment.id,))
        data = endpoint_data(iv_data, doses=(0, 10)) | management("form", 3)
        # an untouched extra form only has the defaults of its choice fields
        data |= {"form-2-difference_control": constants.DifferenceControl.NC}
        data |= {"form-2-significant_control": constants.Significance.NR}
        resp = make_client(iv_roles.team).post(url, data=data)
        assert resp.status_code == 302
        assert models.IVEndpoint.objects.get(name="Endpoint 2").groups.count() == 2

    def test_post_deleted_group_ignored(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpoint_create", args=(iv_data.experiment.id,))
        data = endpoint_data(iv_data, doses=(0, 10, 100)) | {"form-1-DELETE": "on"}
        resp = make_client(iv_roles.team).post(url, data=data)
        assert resp.status_code == 302
        endpoint = models.IVEndpoint.objects.get(name="Endpoint 2")
        assert [(g.dose_group_id, g.dose) for g in endpoint.groups.all()] == [(0, 0.0), (1, 100.0)]

    def test_post_invalid(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpoint_create", args=(iv_data.experiment.id,))
        n = models.IVEndpoint.objects.count()
        data = endpoint_data(iv_data, additional_fields="{bad json")
        resp = make_client(iv_roles.team).post(url, data=data)
        assert resp.status_code == 200
        assert resp.context["form"].errors["additional_fields"]
        assert models.IVEndpoint.objects.count() == n


@pytest.mark.django_db
class TestEndpointDetail:
    def test_get(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpoint_detail", args=(iv_data.endpoint.id,))
        resp = make_client(iv_roles.reviewer).get(url)
        assert resp.status_code == 200
        assert resp.context["object"] == iv_data.endpoint


@pytest.mark.django_db
class TestEndpointUpdate:
    def url(self, endpoint):
        return reverse("invitro:endpoint_update", args=(endpoint.id,))

    def post_data(self, iv_data, groups=None, **kw) -> dict:
        data = {k: v for k, v in endpoint_data(iv_data).items() if not k.startswith("form-")}
        data |= {"name": "Updated"} | kw
        data |= groups if groups is not None else existing_group_data(iv_data)
        data |= management("benchmarks", 1, 1)
        data |= {
            "benchmarks-0-id": iv_data.benchmark.id,
            "benchmarks-0-endpoint": iv_data.endpoint.id,
            "benchmarks-0-benchmark": "IC50",
            "benchmarks-0-value": 99.9,
        }
        return data

    def test_get(self, iv_data, iv_roles, make_client):
        resp = make_client(iv_roles.team).get(self.url(iv_data.endpoint))
        assert resp.status_code == 200
        assert len(resp.context["formset"].forms) == 3
        assert len(resp.context["benchmark_formset"].forms) == 2

    def test_get_without_groups(self, iv_data, iv_roles, make_client):
        iv_data.endpoint.groups.all().delete()
        resp = make_client(iv_roles.team).get(self.url(iv_data.endpoint))
        assert resp.status_code == 200
        assert len(resp.context["formset"].forms) == 1  # a blank form is added

    def test_post_unchanged_groups(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team)
        resp = client.post(self.url(iv_data.endpoint), data=self.post_data(iv_data))
        assert resp.status_code == 302
        iv_data.endpoint.refresh_from_db()
        assert iv_data.endpoint.name == "Updated"
        assert [g.dose_group_id for g in iv_data.endpoint.groups.all()] == [0, 1, 2]
        iv_data.benchmark.refresh_from_db()
        assert iv_data.benchmark.value == 99.9

    def test_post_group_changes(self, iv_data, iv_roles, make_client):
        groups = existing_group_data(iv_data, {1: {"DELETE": "on"}, 2: {"dose": 200}})
        groups |= management("form", 4, 3) | group_data(3, 300)
        client = make_client(iv_roles.team)
        resp = client.post(self.url(iv_data.endpoint), data=self.post_data(iv_data, groups=groups))
        assert resp.status_code == 302
        pairs = [(g.dose_group_id, g.dose) for g in iv_data.endpoint.groups.all()]
        assert pairs == [(0, 0.0), (1, 200.0), (2, 300.0)]

    def test_post_skips_unused_extra_forms(self, iv_data, iv_roles, make_client):
        groups = existing_group_data(iv_data) | management("form", 4, 3)
        groups |= {"form-3-difference_control": constants.DifferenceControl.NC}
        groups |= {"form-3-significant_control": constants.Significance.NR}
        client = make_client(iv_roles.team)
        resp = client.post(self.url(iv_data.endpoint), data=self.post_data(iv_data, groups=groups))
        assert resp.status_code == 302
        assert iv_data.endpoint.groups.count() == 3

    def test_post_new_benchmark(self, iv_data, iv_roles, make_client):
        data = self.post_data(iv_data) | management("benchmarks", 2, 1)
        data |= {
            "benchmarks-1-endpoint": iv_data.endpoint.id,
            "benchmarks-1-benchmark": "IC10",
            "benchmarks-1-value": 5,
        }
        resp = make_client(iv_roles.team).post(self.url(iv_data.endpoint), data=data)
        assert resp.status_code == 302
        assert iv_data.endpoint.benchmarks.count() == 2

    def test_post_invalid_benchmark_ignored(self, iv_data, iv_roles, make_client):
        data = self.post_data(iv_data) | {"benchmarks-0-value": "not a number"}
        resp = make_client(iv_roles.team).post(self.url(iv_data.endpoint), data=data)
        assert resp.status_code == 302
        iv_data.benchmark.refresh_from_db()
        assert iv_data.benchmark.value == 68.4

    def test_post_invalid(self, iv_data, iv_roles, make_client):
        data = self.post_data(iv_data, additional_fields="{bad json")
        resp = make_client(iv_roles.team).post(self.url(iv_data.endpoint), data=data)
        assert resp.status_code == 200
        assert resp.context["form"].errors["additional_fields"]
        iv_data.endpoint.refresh_from_db()
        assert iv_data.endpoint.name == "Endpoint 1"


@pytest.mark.django_db
class TestEndpointDelete:
    def test_delete(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:endpoint_delete", args=(iv_data.endpoint.id,))
        client = make_client(iv_roles.team)
        assert client.get(url).status_code == 200
        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == iv_data.experiment.get_absolute_url()
        assert not models.IVEndpoint.objects.filter(id=iv_data.endpoint.id).exists()


@pytest.mark.django_db
class TestEndpointFilterList:
    def url(self, assessment, **query):
        url = reverse("invitro:endpoint_list", args=(assessment.id,))
        return url + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")

    def test_list(self, iv_data, iv_roles, make_client):
        resp = make_client(iv_roles.reviewer).get(self.url(iv_data.assessment))
        assert resp.status_code == 200
        assert list(resp.context["object_list"]) == [iv_data.endpoint]

    def test_filter(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.reviewer)
        resp = client.get(self.url(iv_data.assessment, chemical="bisphenol"))
        assert len(resp.context["object_list"]) == 1
        resp = client.get(self.url(iv_data.assessment, chemical="aspirin"))
        assert len(resp.context["object_list"]) == 0

    def test_only_published_for_reviewers(self, iv_data, iv_roles, make_client):
        hidden = build_invitro_data(iv_data.assessment, published=False)
        resp = make_client(iv_roles.reviewer).get(self.url(iv_data.assessment))
        assert list(resp.context["object_list"]) == [iv_data.endpoint]
        resp = make_client(iv_roles.team).get(self.url(iv_data.assessment))
        ids = {e.id for e in resp.context["object_list"]}
        assert ids == {iv_data.endpoint.id, hidden.endpoint.id}

    def test_other_assessment_excluded(self, iv_data, iv_roles, make_client):
        other = baker.make("assessment.Assessment")
        resp = make_client(iv_roles.admin).get(self.url(other))
        assert list(resp.context["object_list"]) == []
