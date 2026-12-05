import pytest
from django.urls import reverse
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.epimeta import models
from hawc.apps.mgmt import constants
from hawc.apps.mgmt.models import Task

from .data import build_epimeta_data
from .test_forms import protocol_data, result_data


def management(total: int, initial: int = 0) -> dict:
    return {
        "form-TOTAL_FORMS": total,
        "form-INITIAL_FORMS": initial,
        "form-MIN_NUM_FORMS": 0,
        "form-MAX_NUM_FORMS": 1000,
    }


def single_data(index: int, meta_data, **kw) -> dict:
    data = {
        "study": meta_data.single_study.id,
        "exposure_name": f"Created {index}",
        "weight": 0.5,
        "n": 10,
        "estimate": 1.1,
        "lower_ci": 1.0,
        "upper_ci": 1.2,
        "ci_units": 0.95,
        "notes": "",
    }
    return {f"form-{index}-{key}": value for key, value in (data | kw).items()}


def create_result_data(meta_data, singles: int = 1, **kw) -> dict:
    data = result_data(meta_data, **kw) | management(singles)
    for idx in range(singles):
        data |= single_data(idx, meta_data)
    return data


def update_result_data(meta_data, **kw) -> dict:
    """Formset POST data re-submitting the existing single results."""
    data = result_data(meta_data, **kw) | management(len(meta_data.singles), len(meta_data.singles))
    for idx, single in enumerate(meta_data.singles):
        data |= single_data(
            idx,
            meta_data,
            id=single.id,
            study=single.study_id or "",
            exposure_name=single.exposure_name,
            weight=single.weight,
            n=single.n,
            estimate=single.estimate,
            lower_ci=single.lower_ci,
            upper_ci=single.upper_ci,
            notes=single.notes,
        )
    return data


@pytest.mark.django_db
class TestMetaProtocolViews:
    def test_create_get(self, meta_data, meta_roles, make_client):
        url = reverse("meta:protocol_create", args=(meta_data.study.id,))
        resp = make_client(meta_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epimeta/metaprotocol_form.html")
        assert resp.context["form"].instance.study == meta_data.study

    def test_create_post(self, meta_data, meta_roles, make_client):
        url = reverse("meta:protocol_create", args=(meta_data.study.id,))
        resp = make_client(meta_roles.team).post(url, data=protocol_data(meta_data))
        assert resp.status_code == 302
        protocol = models.MetaProtocol.objects.get(name="Protocol 2")
        assert resp.url == protocol.get_absolute_url()
        assert protocol.study == meta_data.study

    def test_create_starts_extraction(self, meta_data, meta_roles, make_client):
        # tasks are created with the study
        prep = Task.objects.get(study=meta_data.study, type=constants.TaskType.PREPARATION)
        prep.status = constants.TaskStatus.STARTED
        prep.save()
        extraction = Task.objects.get(study=meta_data.study, type=constants.TaskType.EXTRACTION)
        assert extraction.status == constants.TaskStatus.NOT_STARTED
        url = reverse("meta:protocol_create", args=(meta_data.study.id,))
        resp = make_client(meta_roles.team).post(url, data=protocol_data(meta_data))
        assert resp.status_code == 302
        prep.refresh_from_db()
        extraction.refresh_from_db()
        assert prep.status != constants.TaskStatus.STARTED
        assert extraction.status == constants.TaskStatus.STARTED
        assert extraction.owner == meta_roles.team

    def test_create_invalid(self, meta_data, meta_roles, make_client):
        url = reverse("meta:protocol_create", args=(meta_data.study.id,))
        resp = make_client(meta_roles.team).post(url, data={})
        assert resp.status_code == 200
        assert resp.context["form"].errors
        assert models.MetaProtocol.objects.count() == 1

    def test_detail(self, meta_data, meta_roles, make_client):
        url = reverse("meta:protocol_detail", args=(meta_data.protocol.id,))
        resp = make_client(meta_roles.reviewer).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epimeta/metaprotocol_detail.html")
        assert resp.context["object"] == meta_data.protocol
        assert resp.context["config"]["app"] == "epiMetaStartup"
        assert resp.context["config"]["page"] == "startupMetaProtocolPage"
        assert resp.context["config"]["data"] == {"id": meta_data.protocol.id}

    def test_update(self, meta_data, meta_roles, make_client):
        url = reverse("meta:protocol_update", args=(meta_data.protocol.id,))
        client = make_client(meta_roles.team)
        assert client.get(url).status_code == 200
        resp = client.post(url, data=protocol_data(meta_data, name="Updated"))
        assert resp.status_code == 302
        assert resp.url == meta_data.protocol.get_absolute_url()
        meta_data.protocol.refresh_from_db()
        assert meta_data.protocol.name == "Updated"

    def test_update_invalid(self, meta_data, meta_roles, make_client):
        url = reverse("meta:protocol_update", args=(meta_data.protocol.id,))
        resp = make_client(meta_roles.team).post(url, data={})
        assert resp.status_code == 200
        assert resp.context["form"].errors

    def test_delete(self, meta_data, meta_roles, make_client):
        url = reverse("meta:protocol_delete", args=(meta_data.protocol.id,))
        client = make_client(meta_roles.team)
        resp = client.get(url)
        assert resp.status_code == 200
        assert resp.context["config"]["page"] == "startupMetaProtocolPage"
        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == meta_data.study.get_absolute_url()
        assert not models.MetaProtocol.objects.filter(id=meta_data.protocol.id).exists()
        assert models.MetaResult.objects.count() == 0


@pytest.mark.django_db
class TestMetaResultCreate:
    def test_get(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        resp = make_client(meta_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epimeta/metaresult_form.html")
        assert resp.context["form"].instance.protocol == meta_data.protocol
        assert len(resp.context["formset"].forms) == 1

    def test_get_initial(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        resp = make_client(meta_roles.team).get(url + f"?initial={meta_data.result.id}")
        assert resp.status_code == 200
        assert resp.context["form"].initial["label"] == "Result 1"

    def test_post(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        data = create_result_data(meta_data, singles=2)
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 302
        result = models.MetaResult.objects.get(label="Result 2")
        assert resp.url == result.get_absolute_url()
        assert result.protocol == meta_data.protocol
        assert list(result.adjustment_factors.all()) == [meta_data.factor]
        singles = result.single_results.order_by("id")
        assert [s.exposure_name for s in singles] == ["Created 0", "Created 1"]
        assert all(s.meta_result == result for s in singles)

    def test_post_unused_extra_form(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        data = result_data(meta_data) | management(1) | {"form-0-ci_units": 0.95}
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 302
        assert models.MetaResult.objects.get(label="Result 2").single_results.count() == 0

    def test_post_invalid_result(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        n = models.MetaResult.objects.count()
        data = create_result_data(meta_data) | {"label": ""}
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 200
        assert resp.context["form"].errors["label"]
        assert models.MetaResult.objects.count() == n

    def test_post_invalid_single_result(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        n = models.MetaResult.objects.count()
        data = create_result_data(meta_data) | {"form-0-weight": 5}
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 200
        assert resp.context["formset"].errors[0]["weight"]
        assert models.MetaResult.objects.count() == n


@pytest.mark.django_db
class TestMetaResultCopy:
    def test_get(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_copy", args=(meta_data.protocol.id,))
        resp = make_client(meta_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/copy_selector.html")
        assert list(resp.context["form"].fields["selector"].queryset) == [meta_data.result]

    def test_post_redirects_to_create(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_copy", args=(meta_data.protocol.id,))
        resp = make_client(meta_roles.team).post(url, data={"selector": meta_data.result.id})
        assert resp.status_code == 302
        create_url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        assert resp.url == f"{create_url}?initial={meta_data.result.id}"

    def test_post_other_protocol_invalid(self, meta_data, meta_roles, make_client):
        other = build_epimeta_data(meta_data.assessment)
        url = reverse("meta:result_copy", args=(meta_data.protocol.id,))
        resp = make_client(meta_roles.team).post(url, data={"selector": other.result.id})
        assert resp.status_code == 200
        assert resp.context["form"].errors["selector"]


@pytest.mark.django_db
class TestMetaResultDetail:
    def test_detail(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_detail", args=(meta_data.result.id,))
        resp = make_client(meta_roles.reviewer).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epimeta/metaresult_detail.html")
        assert resp.context["object"] == meta_data.result
        assert resp.context["config"]["page"] == "startupMetaResultPage"
        assert resp.context["config"]["data"] == {"id": meta_data.result.id}


@pytest.mark.django_db
class TestMetaResultUpdate:
    def test_get(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_update", args=(meta_data.result.id,))
        resp = make_client(meta_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epimeta/metaresult_form.html")
        assert len(resp.context["formset"].forms) == 3  # two existing and one extra

    def test_post(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_update", args=(meta_data.result.id,))
        data = update_result_data(meta_data, label="Updated") | {"form-0-exposure_name": "Edited"}
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 302
        assert resp.url == meta_data.result.get_absolute_url()
        meta_data.result.refresh_from_db()
        assert meta_data.result.label == "Updated"
        names = [s.exposure_name for s in meta_data.result.single_results.order_by("id")]
        assert names == ["Edited", "Single 2"]

    def test_post_add_single_result(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_update", args=(meta_data.result.id,))
        data = update_result_data(meta_data) | management(3, 2) | single_data(2, meta_data)
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 302
        singles = meta_data.result.single_results.order_by("id")
        assert [s.exposure_name for s in singles] == ["Single 1", "Single 2", "Created 2"]

    def test_post_delete_single_result(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_update", args=(meta_data.result.id,))
        data = update_result_data(meta_data) | {"form-1-DELETE": "on"}
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 302
        assert [s.id for s in meta_data.result.single_results.all()] == [meta_data.singles[0].id]

    def test_post_invalid(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_update", args=(meta_data.result.id,))
        data = update_result_data(meta_data) | {"label": ""}
        resp = make_client(meta_roles.team).post(url, data=data)
        assert resp.status_code == 200
        assert resp.context["form"].errors["label"]
        meta_data.result.refresh_from_db()
        assert meta_data.result.label == "Result 1"


@pytest.mark.django_db
class TestMetaResultDelete:
    def test_delete(self, meta_data, meta_roles, make_client):
        url = reverse("meta:result_delete", args=(meta_data.result.id,))
        client = make_client(meta_roles.team)
        resp = client.get(url)
        assert resp.status_code == 200
        assert resp.context["config"]["page"] == "startupMetaResultPage"
        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == meta_data.protocol.get_absolute_url()
        assert not models.MetaResult.objects.filter(id=meta_data.result.id).exists()
        assert models.SingleResult.objects.count() == 0


@pytest.mark.django_db
class TestMetaResultFilterList:
    def _url(self, meta_data):
        return reverse("meta:result_list", args=(meta_data.assessment.id,))

    def test_list(self, meta_data, meta_roles, make_client):
        resp = make_client(meta_roles.reviewer).get(self._url(meta_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epimeta/metaresult_list.html")
        (result,) = resp.context["object_list"]
        assert result == meta_data.result
        assert result.ci_units_percentage == pytest.approx(95)

    def test_ci_units_null(self, meta_data, meta_roles, make_client):
        meta_data.result.ci_units = None
        meta_data.result.save()
        resp = make_client(meta_roles.reviewer).get(self._url(meta_data))
        (result,) = resp.context["object_list"]
        assert result.ci_units_percentage is None

    def test_filter(self, meta_data, meta_roles, make_client):
        client = make_client(meta_roles.reviewer)
        resp = client.get(self._url(meta_data) + "?label=nope")
        assert list(resp.context["object_list"]) == []
        resp = client.get(self._url(meta_data) + "?health_outcome=asthma")
        assert list(resp.context["object_list"]) == [meta_data.result]

    def test_unpublished_hidden_from_reviewers(self, meta_data, meta_roles, make_client):
        meta_data.study.published = False
        meta_data.study.save()
        resp = make_client(meta_roles.reviewer).get(self._url(meta_data))
        assert list(resp.context["object_list"]) == []
        resp = make_client(meta_roles.team).get(self._url(meta_data))
        assert list(resp.context["object_list"]) == [meta_data.result]
