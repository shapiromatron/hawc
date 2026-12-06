import pytest
from django.core.cache import cache
from django.urls import reverse
from model_bakery import baker

from hawc.apps.assessment.models import Log
from hawc.apps.epi import models

from .api_data import (
    build_unpublished,
    comparison_set_payload,
    exposure_payload,
    group_payload,
    group_result_payload,
    numerical_description_payload,
    outcome_payload,
    result_payload,
    study_population_payload,
)

JSON = "?format=json"
BULK = {"X-CUSTOM-BULK-OPERATION": "1"}


def _results(resp) -> list[dict]:
    """Rows from a paginated list response."""
    assert resp.status_code == 200, resp.content
    return resp.json()["results"]


def _criteria_payload(data, **kw) -> dict:
    return {"assessment": data.assessment.id, "description": "New criteria", **kw}


def _extra_group_result_payload(data, **kw) -> dict:
    group = baker.make("epi.Group", comparison_set=data.comparison_set, group_id=9, sex="B")
    return group_result_payload(data, group=group.id, **kw)


def _log_exists(verb: str, obj) -> bool:
    meta = obj._meta
    return Log.objects.filter(
        assessment=obj.get_assessment(),
        message__startswith=f"{verb} {meta.app_label}.{meta.model_name} #{obj.id}:",
    ).exists()


# (basename, model, existing object, create payload, field to update)
EDITABLE = [
    ("criteria", models.Criteria, lambda d: d.inclusion, _criteria_payload, "description"),
    (
        "study-population",
        models.StudyPopulation,
        lambda d: d.study_population,
        study_population_payload,
        "name",
    ),
    ("exposure", models.Exposure, lambda d: d.exposure, exposure_payload, "name"),
    ("outcome", models.Outcome, lambda d: d.outcome, outcome_payload, "name"),
    ("result", models.Result, lambda d: d.result, result_payload, "name"),
    ("set", models.ComparisonSet, lambda d: d.comparison_set, comparison_set_payload, "name"),
    ("group", models.Group, lambda d: d.group_1, group_payload, "name"),
    (
        "group-result",
        models.GroupResult,
        lambda d: d.group_results[0],
        _extra_group_result_payload,
        "p_value",
    ),
    (
        "numerical-descriptions",
        models.GroupNumericalDescriptions,
        lambda d: d.description,
        numerical_description_payload,
        "description",
    ),
]
EDITABLE_PARAMS = [pytest.param(*case, id=case[0]) for case in EDITABLE]
EDITABLE_ARGS = "basename,model,getter,payload,field"


@pytest.fixture
def unpublished(epi_data):
    return build_unpublished(epi_data.assessment, epi_data.country)


@pytest.fixture(autouse=True)
def clear_heatmap_cache(epi_data):
    keys = [
        f"assessment-{epi_data.assessment.id}-epi-{kind}-heatmap-unpub-{flag}"
        for kind in ("study", "result")
        for flag in (True, False)
    ]
    cache.delete_many(keys)
    yield
    cache.delete_many(keys)


@pytest.mark.django_db
class TestEpiAssessmentViewSet:
    @pytest.mark.parametrize(
        ("name", "published", "all_rows"),
        [("export", 2, 3), ("study-heatmap", 1, 2), ("result-heatmap", 1, 2)],
    )
    def test_permissions(
        self, epi_data, epi_roles, unpublished, name, published, all_rows, make_client
    ):
        url = reverse(f"epi:api:assessment-{name}", args=(epi_data.assessment.id,)) + JSON

        # private assessment; non-members cannot view
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(epi_roles.other, api=True).get(url).status_code == 403

        # only published content by default
        for user in (epi_roles.reviewer, epi_roles.team, epi_roles.pm, epi_roles.admin):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            assert len(resp.json()) == published

        # team members can request unpublished data
        for user in (epi_roles.team, epi_roles.pm, epi_roles.admin):
            resp = make_client(user, api=True).get(url + "&unpublished=true")
            assert resp.status_code == 200
            assert len(resp.json()) == all_rows

        # reviewers cannot
        resp = make_client(epi_roles.reviewer, api=True).get(url + "&unpublished=true")
        assert resp.status_code == 403

    @pytest.mark.parametrize("name", ["export", "study-heatmap", "result-heatmap"])
    def test_public_assessment(self, epi_data, name, make_client):
        epi_data.assessment.public_on = "2020-01-01T00:00:00Z"
        epi_data.assessment.save()
        url = reverse(f"epi:api:assessment-{name}", args=(epi_data.assessment.id,)) + JSON
        assert make_client(api=True).get(url).status_code == 200
        # still cannot request unpublished data
        assert make_client(api=True).get(url + "&unpublished=true").status_code == 403

    @pytest.mark.parametrize("name", ["export", "study-heatmap", "result-heatmap"])
    def test_invalid_query(self, epi_data, epi_roles, name, make_client):
        url = reverse(f"epi:api:assessment-{name}", args=(epi_data.assessment.id,))
        resp = make_client(epi_roles.pm, api=True).get(url, {"format": "json", "unpublished": "x"})
        assert resp.status_code == 400

    def test_export_content(self, epi_data, epi_roles, unpublished, make_client):
        url = reverse("epi:api:assessment-export", args=(epi_data.assessment.id,)) + JSON
        client = make_client(epi_roles.pm, api=True)

        rows = client.get(url).json()
        assert [r["group-name"] for r in rows] == ["Low", "High"]
        assert {r["outcome-name"] for r in rows} == {"Outcome 1"}
        assert {r["sp-name"] for r in rows} == {"Population 1"}
        assert {r["result-name"] for r in rows} == {"Result 1"}

        rows = client.get(url + "&unpublished=true").json()
        assert {r["outcome-name"] for r in rows} == {"Outcome 1", "Unpublished outcome"}

    def test_study_heatmap_content(self, epi_data, epi_roles, unpublished, make_client):
        url = reverse("epi:api:assessment-study-heatmap", args=(epi_data.assessment.id,)) + JSON
        client = make_client(epi_roles.pm, api=True)

        (row,) = client.get(url).json()
        assert row["study id"] == epi_data.study.id
        assert row["study design"] == "Cohort"

        rows = client.get(url + "&unpublished=true").json()
        assert {r["study id"] for r in rows} == {epi_data.study.id, unpublished.study.id}

    def test_result_heatmap_content(self, epi_data, epi_roles, unpublished, make_client):
        url = reverse("epi:api:assessment-result-heatmap", args=(epi_data.assessment.id,)) + JSON
        client = make_client(epi_roles.pm, api=True)

        (row,) = client.get(url).json()
        assert row["result id"] == epi_data.result.id
        assert row["outcome name"] == "Outcome 1"

        rows = client.get(url + "&unpublished=true").json()
        assert {r["result id"] for r in rows} == {epi_data.result.id, unpublished.result.id}

    @pytest.mark.parametrize("name", ["study-heatmap", "result-heatmap"])
    def test_heatmap_cached(self, epi_data, epi_roles, unpublished, name, make_client):
        url = reverse(f"epi:api:assessment-{name}", args=(epi_data.assessment.id,)) + JSON
        client = make_client(epi_roles.pm, api=True)
        assert len(client.get(url).json()) == 1
        assert len(client.get(url + "&unpublished=true").json()) == 2

        # removing data does not change the cached responses; published and unpublished are separate
        unpublished.study.delete()
        assert len(client.get(url).json()) == 1
        assert len(client.get(url + "&unpublished=true").json()) == 2

    def test_not_found(self, epi_roles, make_client):
        url = reverse("epi:api:assessment-export", args=(999999,))
        assert make_client(epi_roles.admin, api=True).get(url).status_code == 404


@pytest.mark.django_db
class TestMetadata:
    def test_permissions(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:metadata-detail", args=(epi_data.assessment.id,))
        for user in (None, epi_roles.other):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 403
        for user in (epi_roles.reviewer, epi_roles.team, epi_roles.pm, epi_roles.admin):
            assert make_client(user, api=True).get(url).status_code == 200

    def test_public(self, epi_data, make_client):
        epi_data.assessment.public_on = "2020-01-01T00:00:00Z"
        epi_data.assessment.save()
        url = reverse("epi:api:metadata-detail", args=(epi_data.assessment.id,))
        assert make_client(api=True).get(url).status_code == 200

    def test_content(self, epi_data, epi_roles, make_client):
        other = baker.make("epi.AdjustmentFactor", description="Other assessment factor")
        url = reverse("epi:api:metadata-detail", args=(epi_data.assessment.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert {
            "study",
            "study_population",
            "outcome",
            "result",
            "group_result",
            "group",
            "group_numerical_descriptions",
            "exposure",
            "central_tendency",
        } <= set(data)
        assert data["study_population"]["design"]["CO"] == "Cohort"
        assert data["study_population"]["countries"]["US"] == "United States"
        assert data["study_population"]["assessment_specific_criteria"] == {
            str(epi_data.inclusion.id): "Adult",
            str(epi_data.exclusion.id): "Pregnant",
            str(epi_data.confounding.id): "Smoking",
        }
        # adjustment factors are limited to the assessment
        assert data["result"]["assessment_specific_adjustment_factors"] == {
            str(epi_data.adjustment_factor.id): "Age"
        }
        assert str(other.id) not in data["result"]["assessment_specific_adjustment_factors"]
        assert data["exposure"]["dose_units"][str(epi_data.units.id)] == "ng/mL"
        assert data["group"]["ethnicities"][str(epi_data.ethnicity.id)] == "Ethnicity 1"

    def test_not_found(self, epi_roles, make_client):
        url = reverse("epi:api:metadata-detail", args=(999999,))
        assert make_client(epi_roles.admin, api=True).get(url).status_code == 404

    def test_no_list(self, epi_roles, make_client):
        resp = make_client(epi_roles.admin, api=True).get("/epi/api/metadata/")
        assert resp.status_code == 404


@pytest.mark.django_db
class TestEditViewSets:
    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_list_and_retrieve(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        item = getter(epi_data)
        list_url = reverse(f"epi:api:{basename}-list")
        query = {"assessment_id": epi_data.assessment.id}
        detail_url = reverse(f"epi:api:{basename}-detail", args=(item.id,))

        for user in (epi_roles.reviewer, epi_roles.team, epi_roles.pm, epi_roles.admin):
            client = make_client(user, api=True)
            resp = client.get(list_url, query)
            assert item.id in [row["id"] for row in _results(resp)]
            assert client.get(detail_url).json()["id"] == item.id
        for user in (None, epi_roles.other):
            client = make_client(user, api=True)
            assert client.get(list_url, query).status_code == 403
            assert client.get(detail_url).status_code == 403

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_list_pagination(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        resp = make_client(epi_roles.pm, api=True).get(
            reverse(f"epi:api:{basename}-list"), {"assessment_id": epi_data.assessment.id}
        )
        data = resp.json()
        assert set(data) == {"count", "next", "previous", "results"}
        assert data["count"] == len(data["results"]) >= 1

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_list_requires_assessment(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        client = make_client(epi_roles.pm, api=True)
        assert client.get(reverse(f"epi:api:{basename}-list")).status_code == 400
        assert (
            client.get(reverse(f"epi:api:{basename}-list"), {"assessment_id": 999999}).status_code
            == 400
        )

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_other_assessment_not_listed(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        other = baker.make("assessment.Assessment")
        resp = make_client(epi_roles.admin, api=True).get(
            reverse(f"epi:api:{basename}-list"), {"assessment_id": other.id}
        )
        assert _results(resp) == []

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_retrieve_not_found(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        url = reverse(f"epi:api:{basename}-detail", args=(999999,))
        assert make_client(epi_roles.admin, api=True).get(url).status_code == 404

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_create(
        self, epi_data, epi_roles, basename, model, getter, payload, field, role, make_client
    ):
        client = make_client(getattr(epi_roles, role), api=True)
        body = payload(epi_data)
        n = model.objects.count()
        resp = client.post(reverse(f"epi:api:{basename}-list"), body, format="json")
        assert resp.status_code == 201, resp.content
        assert model.objects.count() == n + 1
        created = model.objects.get(id=resp.json()["id"])
        assert created.get_assessment() == epi_data.assessment
        assert _log_exists("Created", created)

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_create_denied(
        self, epi_data, epi_roles, basename, model, getter, payload, field, role, make_client
    ):
        client = make_client(getattr(epi_roles, role) if role else None, api=True)
        body = payload(epi_data)
        n = model.objects.count()
        resp = client.post(reverse(f"epi:api:{basename}-list"), body, format="json")
        assert resp.status_code == 403
        assert model.objects.count() == n

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_create_not_editable(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        body = payload(epi_data)
        epi_data.assessment.editable = False
        epi_data.assessment.save()
        resp = make_client(epi_roles.team, api=True).post(
            reverse(f"epi:api:{basename}-list"), body, format="json"
        )
        assert resp.status_code == 403

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_create_invalid(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        n = model.objects.count()
        resp = make_client(epi_roles.team, api=True).post(
            reverse(f"epi:api:{basename}-list"), {}, format="json"
        )
        assert resp.status_code == 400
        assert resp.json()
        assert model.objects.count() == n

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_update(
        self, epi_data, epi_roles, basename, model, getter, payload, field, role, make_client
    ):
        item = getter(epi_data)
        url = reverse(f"epi:api:{basename}-detail", args=(item.id,))
        value = 0.25 if field == "p_value" else f"updated by {role}"
        resp = make_client(getattr(epi_roles, role), api=True).patch(
            url, {field: value}, format="json"
        )
        assert resp.status_code == 200, resp.content
        item.refresh_from_db()
        assert getattr(item, field) == value
        assert _log_exists("Updated", item)

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_update_denied(
        self, epi_data, epi_roles, basename, model, getter, payload, field, role, make_client
    ):
        item = getter(epi_data)
        before = getattr(item, field)
        url = reverse(f"epi:api:{basename}-detail", args=(item.id,))
        client = make_client(getattr(epi_roles, role) if role else None, api=True)
        value = 0.25 if field == "p_value" else "nope"
        assert client.patch(url, {field: value}, format="json").status_code == 403
        item.refresh_from_db()
        assert getattr(item, field) == before

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    def test_put_not_allowed(
        self, epi_data, epi_roles, basename, model, getter, payload, field, make_client
    ):
        url = reverse(f"epi:api:{basename}-detail", args=(getter(epi_data).id,))
        resp = make_client(epi_roles.pm, api=True).put(url, payload(epi_data), format="json")
        assert resp.status_code == 405

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_delete(
        self, epi_data, epi_roles, basename, model, getter, payload, field, role, make_client
    ):
        item = getter(epi_data)
        url = reverse(f"epi:api:{basename}-detail", args=(item.id,))
        resp = make_client(getattr(epi_roles, role), api=True).delete(url)
        assert resp.status_code == 204
        assert not model.objects.filter(id=item.id).exists()
        assert Log.objects.filter(
            assessment=epi_data.assessment,
            message__startswith=f"Deleted epi.{model.__name__.lower()}",
        ).exists()

    @pytest.mark.parametrize(EDITABLE_ARGS, EDITABLE_PARAMS)
    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_delete_denied(
        self, epi_data, epi_roles, basename, model, getter, payload, field, role, make_client
    ):
        item = getter(epi_data)
        url = reverse(f"epi:api:{basename}-detail", args=(item.id,))
        client = make_client(getattr(epi_roles, role) if role else None, api=True)
        assert client.delete(url).status_code == 403
        assert model.objects.filter(id=item.id).exists()


@pytest.fixture
def foreign(epi_data):
    """Objects in a different assessment."""
    data = build_unpublished(baker.make("assessment.Assessment"), epi_data.country)
    data.exposure = baker.make("epi.Exposure", study_population=data.study_population)
    return data


def _patch(client, basename, obj, body):
    url = reverse(f"epi:api:{basename}-detail", args=(obj.id,))
    return client.patch(url, body, format="json")


def _post(client, basename, body):
    return client.post(reverse(f"epi:api:{basename}-list"), body, format="json")


@pytest.mark.django_db
class TestStudyPopulation:
    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:study-population-detail", args=(epi_data.study_population.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Population 1"
        assert data["design"] == "Cohort"
        assert data["study"]["id"] == epi_data.study.id
        assert [c["code"] for c in data["countries"]] == ["US"]
        assert {c["id"]: c["criteria_type"] for c in data["criteria"]} == {
            epi_data.inclusion.id: "Inclusion",
            epi_data.exclusion.id: "Exclusion",
            epi_data.confounding.id: "Confounding",
        }
        assert [o["id"] for o in data["outcomes"]] == [epi_data.outcome.id]
        assert [e["id"] for e in data["exposures"]] == [epi_data.exposure.id]
        assert [c["id"] for c in data["comparison_sets"]] == [epi_data.comparison_set.id]

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({}, {"study"}),
            ({"study": -1}, {"study"}),
            ({"study": "study"}, {"study"}),
            ({"study": "ID"}, {"countries", "design", "name"}),
            ({"study": "ID", "countries": ["ZZZ"]}, {"countries"}),
            ({"study": "ID", "countries": [1]}, {"countries"}),
            ({"study": "ID", "design": "bad"}, {"design"}),
            ({"study": "ID", "eligible_n": "text", "invited_n": {}}, {"eligible_n", "invited_n"}),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, body, keys, make_client):
        body = {k: epi_data.study.id if v == "ID" else v for k, v in body.items()}
        resp = _post(make_client(epi_roles.team, api=True), "study-population", body)
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create(self, epi_data, epi_roles, make_client):
        body = study_population_payload(epi_data, design="cohort", state="Ohio", participant_n=10)
        resp = _post(make_client(epi_roles.team, api=True), "study-population", body)
        assert resp.status_code == 201, resp.content
        assert resp.json()["design"] == "Cohort"
        created = models.StudyPopulation.objects.get(id=resp.json()["id"])
        assert created.design == "CO"
        assert created.state == "Ohio"
        assert created.participant_n == 10
        assert list(created.countries.values_list("code", flat=True)) == ["US"]
        assert not created.spcriteria.exists()

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        body = study_population_payload(epi_data, study=foreign.study.id)
        resp = _post(make_client(epi_roles.team, api=True), "study-population", body)
        assert resp.status_code == 403

    def test_create_criteria(self, epi_data, epi_roles, make_client):
        existing = baker.make("epi.Criteria", assessment=epi_data.assessment, description="Named")
        body = study_population_payload(
            epi_data,
            inclusion_criteria=[epi_data.inclusion.id, "Named", "Brand new"],
            exclusion_criteria=[epi_data.exclusion.id],
            confounding_criteria=[],
        )
        resp = _post(make_client(epi_roles.team, api=True), "study-population", body)
        assert resp.status_code == 201, resp.content

        created = models.StudyPopulation.objects.get(id=resp.json()["id"])
        got = {(spc.criteria_type, spc.criteria.description) for spc in created.spcriteria.all()}
        assert got == {("I", "Adult"), ("I", "Named"), ("I", "Brand new"), ("E", "Pregnant")}
        assert [c["description"] for c in resp.json()["criteria"] if c["id"] == existing.id] == [
            "Named"
        ]
        # existing criteria are reused by name, new criteria are created in the assessment
        assert (
            models.Criteria.objects.filter(
                assessment=epi_data.assessment, description="Named"
            ).count()
            == 1
        )
        assert models.Criteria.objects.filter(
            assessment=epi_data.assessment, description="Brand new"
        ).exists()

    @pytest.mark.parametrize("criteria", [[999999], [""]])
    def test_create_invalid_criteria(self, epi_data, epi_roles, criteria, make_client):
        n = models.StudyPopulation.objects.count()
        body = study_population_payload(epi_data, inclusion_criteria=criteria)
        resp = _post(make_client(epi_roles.team, api=True), "study-population", body)
        assert resp.status_code == 400
        # nothing persisted
        assert models.StudyPopulation.objects.count() == n

    def test_update_criteria(self, epi_data, epi_roles, make_client):
        new = baker.make("epi.Criteria", assessment=epi_data.assessment, description="Added")
        body = {
            "name": "Renamed",
            # keep one, add an existing (by id), add a new (by name), and drop none
            "inclusion_criteria": [epi_data.inclusion.id, new.id, "Created on update"],
            # drop all
            "exclusion_criteria": [],
            # a criteria can be used by more than one type
            "confounding_criteria": ["Smoking", epi_data.inclusion.id],
        }
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "study-population",
            epi_data.study_population,
            body,
        )
        assert resp.status_code == 200, resp.content
        epi_data.study_population.refresh_from_db()
        assert epi_data.study_population.name == "Renamed"
        got = {
            (spc.criteria_type, spc.criteria.description)
            for spc in epi_data.study_population.spcriteria.all()
        }
        assert got == {
            ("I", "Adult"),
            ("I", "Added"),
            ("I", "Created on update"),
            ("C", "Smoking"),
            ("C", "Adult"),
        }
        assert _log_exists("Updated", epi_data.study_population)

    def test_update_without_criteria_keeps_criteria(self, epi_data, epi_roles, make_client):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "study-population",
            epi_data.study_population,
            {"name": "Renamed"},
        )
        assert resp.status_code == 200
        assert epi_data.study_population.spcriteria.count() == 3

    def test_update_criteria_unchanged(self, epi_data, epi_roles, make_client):
        before = set(epi_data.study_population.spcriteria.values_list("id", flat=True))
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "study-population",
            epi_data.study_population,
            {"inclusion_criteria": [epi_data.inclusion.id]},
        )
        assert resp.status_code == 200
        after = set(epi_data.study_population.spcriteria.values_list("id", flat=True))
        assert before == after

    def test_update_invalid_criteria_rolls_back(self, epi_data, epi_roles, make_client):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "study-population",
            epi_data.study_population,
            {"name": "Renamed", "exclusion_criteria": [], "inclusion_criteria": [999999]},
        )
        assert resp.status_code == 400
        epi_data.study_population.refresh_from_db()
        assert epi_data.study_population.name == "Population 1"
        assert epi_data.study_population.spcriteria.count() == 3

    def test_update_countries(self, epi_data, epi_roles, make_client):
        other = baker.make("epi.Country", code="ZZ", name="Zedland")
        client = make_client(epi_roles.team, api=True)
        resp = _patch(
            client, "study-population", epi_data.study_population, {"countries": ["ZZ", "US"]}
        )
        assert resp.status_code == 200, resp.content
        assert set(epi_data.study_population.countries.all()) == {other, epi_data.country}

        # not changed if not provided
        resp = _patch(client, "study-population", epi_data.study_population, {"name": "Renamed"})
        assert resp.status_code == 200
        assert epi_data.study_population.countries.count() == 2

        resp = _patch(client, "study-population", epi_data.study_population, {"countries": ["ZZZ"]})
        assert resp.status_code == 400
        assert "countries" in resp.json()

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "study-population",
            epi_data.study_population,
            {"study": foreign.study.id},
        )
        assert resp.status_code == 403
        epi_data.study_population.refresh_from_db()
        assert epi_data.study_population.study_id == epi_data.study.id

    def test_update_other_assessment_denied(self, epi_roles, foreign, make_client):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "study-population",
            foreign.study_population,
            {"name": "nope"},
        )
        assert resp.status_code == 403

    def test_delete_cascades(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:study-population-detail", args=(epi_data.study_population.id,))
        assert make_client(epi_roles.team, api=True).delete(url).status_code == 204
        assert not models.Outcome.objects.filter(id=epi_data.outcome.id).exists()
        assert not models.Exposure.objects.filter(id=epi_data.exposure.id).exists()


@pytest.mark.django_db
class TestCriteria:
    def test_create_is_idempotent(self, epi_data, epi_roles, make_client):
        client = make_client(epi_roles.team, api=True)
        body = _criteria_payload(epi_data, description="Brand new")
        first = _post(client, "criteria", body)
        second = _post(client, "criteria", body)
        assert first.status_code == second.status_code == 201
        assert first.json()["id"] == second.json()["id"]
        assert (
            models.Criteria.objects.filter(
                assessment=epi_data.assessment, description="Brand new"
            ).count()
            == 1
        )

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({}, {"description", "assessment"}),
            ({"description": "ok", "assessment": 999999}, {"assessment"}),
            ({"description": {}, "assessment": "ASSESSMENT"}, {"description"}),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, body, keys, make_client):
        body = {k: epi_data.assessment.id if v == "ASSESSMENT" else v for k, v in body.items()}
        resp = _post(make_client(epi_roles.team, api=True), "criteria", body)
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create_other_assessment_denied(self, epi_roles, foreign, make_client):
        body = {"description": "nope", "assessment": foreign.study.assessment_id}
        assert _post(make_client(epi_roles.team, api=True), "criteria", body).status_code == 403

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "criteria",
            epi_data.inclusion,
            {"assessment": foreign.study.assessment_id},
        )
        assert resp.status_code == 403


@pytest.mark.django_db
class TestExposure:
    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:exposure-detail", args=(epi_data.exposure.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Exposure 1"
        assert data["dtxsid"]["dtxsid"] == "DTXSID7020182"
        assert data["metric_units"]["name"] == "ng/mL"
        assert data["study_population"]["id"] == epi_data.study_population.id
        assert [ct["id"] for ct in data["central_tendencies"]] == [epi_data.central_tendency.id]
        assert data["central_tendencies"][0]["estimate_type"] == "mean"

    def test_create(self, epi_data, epi_roles, make_client):
        resp = _post(make_client(epi_roles.team, api=True), "exposure", exposure_payload(epi_data))
        assert resp.status_code == 201, resp.content
        # write serializer is used
        assert resp.json()["metric_units"]["name"] == "ng/mL"
        (ct,) = resp.json()["central_tendencies"]
        assert ct["estimate"] == 2.5
        assert ct["estimate_type"] == "mean"
        assert ct["variance_type"] == "SD"
        created = models.Exposure.objects.get(id=resp.json()["id"])
        assert created.dtxsid == epi_data.dsstox
        assert created.metric_units == epi_data.units
        assert created.central_tendencies.count() == 1

    def test_create_multiple_central_tendencies(self, epi_data, epi_roles, make_client):
        cts = [
            {"estimate": 1, "estimate_type": "mean", "variance_type": "SD"},
            {"estimate": 2, "estimate_type": "median", "variance_type": "SEM"},
        ]
        body = exposure_payload(epi_data, central_tendencies=cts, metric_units=epi_data.units.id)
        resp = _post(make_client(epi_roles.team, api=True), "exposure", body)
        assert resp.status_code == 201, resp.content
        assert len(resp.json()["central_tendencies"]) == 2

    @pytest.mark.parametrize("dtxsid", ["DTXSID0000000", "not-a-dtxsid"])
    def test_invalid_dtxsid(self, epi_data, epi_roles, dtxsid, make_client):
        client = make_client(epi_roles.team, api=True)
        n = models.Exposure.objects.count()
        resp = _post(client, "exposure", exposure_payload(epi_data, dtxsid=dtxsid))
        assert resp.status_code == 400
        assert "does not exist in HAWC" in resp.json()[0]
        assert models.Exposure.objects.count() == n

        resp = _patch(client, "exposure", epi_data.exposure, {"dtxsid": dtxsid})
        assert resp.status_code == 400
        epi_data.exposure.refresh_from_db()
        assert epi_data.exposure.dtxsid == epi_data.dsstox

    def test_create_without_dtxsid(self, epi_data, epi_roles, make_client):
        body = exposure_payload(epi_data)
        del body["dtxsid"]
        resp = _post(make_client(epi_roles.team, api=True), "exposure", body)
        assert resp.status_code == 201, resp.content
        assert models.Exposure.objects.get(id=resp.json()["id"]).dtxsid is None

    @pytest.mark.parametrize("cts", ["missing", None, []])
    def test_create_requires_central_tendency(self, epi_data, epi_roles, cts, make_client):
        body = exposure_payload(epi_data)
        if cts == "missing":
            del body["central_tendencies"]
        else:
            body["central_tendencies"] = cts
        n = models.Exposure.objects.count()
        resp = _post(make_client(epi_roles.team, api=True), "exposure", body)
        assert resp.status_code == 400
        assert resp.json() == ["At least one central tendency is required"]
        # exposure creation is rolled back
        assert models.Exposure.objects.count() == n

    def test_create_invalid_central_tendency(self, epi_data, epi_roles, make_client):
        body = exposure_payload(epi_data, central_tendencies=[{"estimate": "text"}])
        n = models.Exposure.objects.count()
        resp = _post(make_client(epi_roles.team, api=True), "exposure", body)
        assert resp.status_code == 400
        assert models.Exposure.objects.count() == n

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({"metric_units": "Unknown units"}, {"metric_units"}),
            ({"study_population": 999999}, {"study_population"}),
            ({"name": ""}, {"name"}),
        ],
    )
    def test_create_invalid_fields(self, epi_data, epi_roles, body, keys, make_client):
        resp = _post(
            make_client(epi_roles.team, api=True), "exposure", exposure_payload(epi_data, **body)
        )
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        body = exposure_payload(epi_data, study_population=foreign.study_population.id)
        assert _post(make_client(epi_roles.team, api=True), "exposure", body).status_code == 403

    def test_update_central_tendencies(self, epi_data, epi_roles, make_client):
        client = make_client(epi_roles.team, api=True)
        cts = [{"estimate": 7.5, "estimate_type": "median", "variance_type": "SEM"}]
        resp = _patch(
            client, "exposure", epi_data.exposure, {"name": "Renamed", "central_tendencies": cts}
        )
        assert resp.status_code == 200, resp.content
        epi_data.exposure.refresh_from_db()
        assert epi_data.exposure.name == "Renamed"
        # existing central tendencies are replaced
        (ct,) = epi_data.exposure.central_tendencies.all()
        assert ct.estimate == 7.5
        assert not models.CentralTendency.objects.filter(id=epi_data.central_tendency.id).exists()
        assert _log_exists("Updated", epi_data.exposure)

    def test_update_without_central_tendencies_keeps_them(self, epi_data, epi_roles, make_client):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "exposure",
            epi_data.exposure,
            {"name": "Renamed"},
        )
        assert resp.status_code == 200
        assert [ct.id for ct in epi_data.exposure.central_tendencies.all()] == [
            epi_data.central_tendency.id
        ]

    @pytest.mark.parametrize("cts", [None, [], [{"estimate": "text"}]])
    def test_update_invalid_central_tendencies_rolls_back(
        self, epi_data, epi_roles, cts, make_client
    ):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "exposure",
            epi_data.exposure,
            {"name": "Renamed", "central_tendencies": cts},
        )
        assert resp.status_code == 400
        epi_data.exposure.refresh_from_db()
        assert epi_data.exposure.name == "Exposure 1"
        assert [ct.id for ct in epi_data.exposure.central_tendencies.all()] == [
            epi_data.central_tendency.id
        ]

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "exposure",
            epi_data.exposure,
            {"study_population": foreign.study_population.id},
        )
        assert resp.status_code == 403


@pytest.mark.django_db
class TestOutcome:
    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:outcome-detail", args=(epi_data.outcome.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Outcome 1"
        assert data["diagnostic"] == "medical records"
        assert data["study_population"]["id"] == epi_data.study_population.id
        assert [r["id"] for r in data["results"]] == [epi_data.result.id]
        assert [c["id"] for c in data["comparison_sets"]] == []

    def test_create_with_effects(self, epi_data, epi_roles, make_client):
        body = outcome_payload(epi_data, diagnostic=2, effects=["Tag 1"], outcome_n=10)
        resp = _post(make_client(epi_roles.team, api=True), "outcome", body)
        assert resp.status_code == 201, resp.content
        created = models.Outcome.objects.get(id=resp.json()["id"])
        assert created.diagnostic == 2
        assert created.outcome_n == 10
        assert list(created.effects.all()) == [epi_data.effect_tag]

    @pytest.mark.parametrize("diagnostic", ["MEDICAL RECORDS", 2])
    def test_diagnostic_lookup(self, epi_data, epi_roles, diagnostic, make_client):
        body = outcome_payload(epi_data, diagnostic=diagnostic)
        resp = _post(make_client(epi_roles.team, api=True), "outcome", body)
        assert resp.status_code == 201, resp.content
        assert models.Outcome.objects.get(id=resp.json()["id"]).diagnostic == 2

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({"diagnostic": -1}, {"diagnostic"}),
            ({"diagnostic": "not a diagnostic"}, {"diagnostic"}),
            ({"assessment": 999999}, {"assessment"}),
            ({"study_population": 999999}, {"study_population"}),
            ({"effects": ["unknown tag"]}, {"effects"}),
            ({"effects": [1]}, {"effects"}),
            ({"name": ""}, {"name"}),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, body, keys, make_client):
        resp = _post(
            make_client(epi_roles.team, api=True), "outcome", outcome_payload(epi_data, **body)
        )
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        client = make_client(epi_roles.team, api=True)
        other_assessment = outcome_payload(epi_data, assessment=foreign.study.assessment_id)
        assert _post(client, "outcome", other_assessment).status_code == 403
        other_population = outcome_payload(epi_data, study_population=foreign.study_population.id)
        assert _post(client, "outcome", other_population).status_code == 403

    def test_update_effects(self, epi_data, epi_roles, make_client):
        client = make_client(epi_roles.team, api=True)
        epi_data.outcome.effects.set([epi_data.effect_tag])

        # not changed if not provided
        resp = _patch(client, "outcome", epi_data.outcome, {"name": "Renamed"})
        assert resp.status_code == 200
        assert list(epi_data.outcome.effects.all()) == [epi_data.effect_tag]

        resp = _patch(client, "outcome", epi_data.outcome, {"effects": []})
        assert resp.status_code == 200
        assert epi_data.outcome.effects.count() == 0

        resp = _patch(client, "outcome", epi_data.outcome, {"effects": ["Tag 1"]})
        assert resp.status_code == 200
        assert list(epi_data.outcome.effects.all()) == [epi_data.effect_tag]

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        client = make_client(epi_roles.team, api=True)
        resp = _patch(
            client, "outcome", epi_data.outcome, {"study_population": foreign.study_population.id}
        )
        assert resp.status_code == 403
        resp = _patch(
            client, "outcome", epi_data.outcome, {"assessment": foreign.study.assessment_id}
        )
        assert resp.status_code == 403


@pytest.mark.django_db
class TestResult:
    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:result-detail", args=(epi_data.result.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Result 1"
        assert data["metric"]["abbreviation"] == "OR"
        assert data["dose_response"] == "monotonic"
        assert data["comparison_set"]["id"] == epi_data.comparison_set.id
        assert [f["description"] for f in data["factors"]] == ["Age"]
        assert [t["name"] for t in data["resulttags"]] == ["Tag 1"]
        assert sorted(r["group"]["name"] for r in data["results"]) == ["High", "Low"]

    def test_create(self, epi_data, epi_roles, make_client):
        body = result_payload(epi_data, metric="Odds Ratio (test)", resulttags=["Tag 1"])
        resp = _post(make_client(epi_roles.team, api=True), "result", body)
        assert resp.status_code == 201, resp.content
        created = models.Result.objects.get(id=resp.json()["id"])
        assert created.metric == epi_data.metric
        assert created.dose_response == 1
        assert list(created.resulttags.all()) == [epi_data.effect_tag]
        assert not created.resfactors.exists()

    def test_create_adjustment_factors(self, epi_data, epi_roles, make_client):
        considered = baker.make(
            "epi.AdjustmentFactor", assessment=epi_data.assessment, description="Considered"
        )
        body = result_payload(
            epi_data,
            factors_applied=[epi_data.adjustment_factor.id, "Sex"],
            factors_considered=[considered.id, "Age"],
        )
        resp = _post(make_client(epi_roles.team, api=True), "result", body)
        assert resp.status_code == 201, resp.content

        created = models.Result.objects.get(id=resp.json()["id"])
        got = {
            (raf.included_in_final_model, raf.adjustment_factor.description)
            for raf in created.resfactors.all()
        }
        assert got == {(True, "Age"), (True, "Sex"), (False, "Considered"), (False, "Age")}
        assert {f["description"] for f in resp.json()["factors"]} == {"Age", "Sex", "Considered"}
        # existing factors are reused by name; new factors are created
        qs = models.AdjustmentFactor.objects.filter(assessment=epi_data.assessment)
        assert qs.filter(description="Age").count() == 1
        assert qs.filter(description="Sex").count() == 1

    @pytest.mark.parametrize("factors", [[999999], [""]])
    def test_create_invalid_adjustment_factors(self, epi_data, epi_roles, factors, make_client):
        n = models.Result.objects.count()
        body = result_payload(epi_data, factors_applied=factors)
        resp = _post(make_client(epi_roles.team, api=True), "result", body)
        assert resp.status_code == 400
        assert models.Result.objects.count() == n

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({"metric": "Unknown"}, {"metric"}),
            ({"dose_response": "unknown"}, {"dose_response"}),
            ({"statistical_power": 99}, {"statistical_power"}),
            ({"estimate_type": "unknown"}, {"estimate_type"}),
            ({"variance_type": "unknown"}, {"variance_type"}),
            ({"outcome": 999999}, {"outcome"}),
            ({"comparison_set": 999999}, {"comparison_set"}),
            ({"resulttags": ["unknown"]}, {"resulttags"}),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, body, keys, make_client):
        resp = _post(
            make_client(epi_roles.team, api=True), "result", result_payload(epi_data, **body)
        )
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        client = make_client(epi_roles.team, api=True)
        body = result_payload(epi_data, outcome=foreign.outcome.id)
        assert _post(client, "result", body).status_code == 403
        body = result_payload(epi_data, comparison_set=foreign.comparison_set.id)
        assert _post(client, "result", body).status_code == 403

    def test_update_adjustment_factors(self, epi_data, epi_roles, make_client):
        result = epi_data.result
        extra = baker.make("epi.AdjustmentFactor", assessment=epi_data.assessment, description="B")
        baker.make(
            "epi.ResultAdjustmentFactor",
            result=result,
            adjustment_factor=extra,
            included_in_final_model=False,
        )
        client = make_client(epi_roles.team, api=True)

        # not changed if not provided
        assert _patch(client, "result", result, {"name": "Renamed"}).status_code == 200
        assert result.resfactors.count() == 2

        # applied: keep one and add a new one by name; considered: remove all
        body = {"factors_applied": [epi_data.adjustment_factor.id, "New"], "factors_considered": []}
        resp = _patch(client, "result", result, body)
        assert resp.status_code == 200, resp.content
        got = {
            (raf.included_in_final_model, raf.adjustment_factor.description)
            for raf in result.resfactors.all()
        }
        assert got == {(True, "Age"), (True, "New")}
        assert models.ResultAdjustmentFactor.objects.filter(id=epi_data.result_factor.id).exists()
        assert _log_exists("Updated", result)

    def test_update_invalid_adjustment_factors_rolls_back(self, epi_data, epi_roles, make_client):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "result",
            epi_data.result,
            {"name": "Renamed", "factors_applied": [], "factors_considered": [999999]},
        )
        assert resp.status_code == 400
        epi_data.result.refresh_from_db()
        assert epi_data.result.name == "Result 1"
        assert epi_data.result.resfactors.count() == 1

    def test_update_resulttags(self, epi_data, epi_roles, make_client):
        client = make_client(epi_roles.team, api=True)
        # not changed if not provided
        assert _patch(client, "result", epi_data.result, {"name": "Renamed"}).status_code == 200
        assert list(epi_data.result.resulttags.all()) == [epi_data.effect_tag]

        assert _patch(client, "result", epi_data.result, {"resulttags": []}).status_code == 200
        assert epi_data.result.resulttags.count() == 0

        resp = _patch(client, "result", epi_data.result, {"resulttags": ["Tag 1"]})
        assert resp.status_code == 200
        assert list(epi_data.result.resulttags.all()) == [epi_data.effect_tag]

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        client = make_client(epi_roles.team, api=True)
        resp = _patch(client, "result", epi_data.result, {"outcome": foreign.outcome.id})
        assert resp.status_code == 403
        resp = _patch(
            client, "result", epi_data.result, {"comparison_set": foreign.comparison_set.id}
        )
        assert resp.status_code == 403


@pytest.mark.django_db
class TestGroupResult:
    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        item = epi_data.group_results[1]
        url = reverse("epi:api:group-result-detail", args=(item.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["group"]["name"] == "High"
        assert data["result"] == epi_data.result.id
        assert data["is_main_finding"] is True
        assert data["main_finding_support"] == "supportive"
        assert data["p_value_qualifier_display"] == "="
        assert data["p_value_text"] == "0.05"

    def test_create_main_finding_lookup(self, epi_data, epi_roles, make_client):
        client = make_client(epi_roles.team, api=True)
        for value in ["Not-Supportive", 0]:
            body = _extra_group_result_payload(epi_data, main_finding_support=value)
            resp = _post(client, "group-result", body)
            assert resp.status_code == 201, resp.content
            assert models.GroupResult.objects.get(id=resp.json()["id"]).main_finding_support == 0

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({"main_finding_support": "unknown"}, {"main_finding_support"}),
            ({"group": 999999}, {"group"}),
            ({"result": 999999}, {"result"}),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, body, keys, make_client):
        body = group_result_payload(epi_data, **body)
        resp = _post(make_client(epi_roles.team, api=True), "group-result", body)
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create_different_assessments(self, epi_data, epi_roles, foreign, make_client):
        client = make_client(epi_roles.team, api=True)
        body = group_result_payload(epi_data, group=foreign.group.id)
        resp = _post(client, "group-result", body)
        assert resp.status_code == 400
        assert "different assessments" in resp.json()["non_field_errors"][0]

        body = group_result_payload(epi_data, result=foreign.result.id)
        assert _post(client, "group-result", body).status_code == 400

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        # the user cannot edit the (consistent) assessment of the supplied objects
        body = {
            "result": foreign.result.id,
            "group": foreign.group.id,
            "main_finding_support": "supportive",
        }
        assert _post(make_client(epi_roles.team, api=True), "group-result", body).status_code == 403

    def test_update_other_assessment(self, epi_data, epi_roles, foreign, make_client):
        item = epi_data.group_results[0]
        client = make_client(epi_roles.team, api=True)

        resp = _patch(client, "group-result", item, {"group": foreign.group.id})
        assert resp.status_code == 400
        assert resp.json()["non_field_errors"] == ["Supplied group is not in the assessment."]

        resp = _patch(client, "group-result", item, {"result": foreign.result.id})
        assert resp.status_code == 400
        assert resp.json()["non_field_errors"] == ["Supplied result is not in the assessment."]

    def test_update_same_assessment(self, epi_data, epi_roles, make_client):
        item = epi_data.group_results[0]
        extra = baker.make("epi.Group", comparison_set=epi_data.comparison_set, group_id=7, sex="B")
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "group-result",
            item,
            {
                "group": extra.id,
                "result": epi_data.result.id,
                "main_finding_support": "inconclusive",
            },
        )
        assert resp.status_code == 200, resp.content
        item.refresh_from_db()
        assert item.group == extra
        assert item.main_finding_support == 1


@pytest.mark.django_db
class TestComparisonSet:
    def test_list_is_links(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:set-list")
        resp = make_client(epi_roles.reviewer, api=True).get(
            url, {"assessment_id": epi_data.assessment.id}
        )
        (row,) = _results(resp)
        assert set(row) == {"id", "name", "url"}
        assert row["name"] == "Comparison set 1"

    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:set-detail", args=(epi_data.comparison_set.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Comparison set 1"
        assert data["exposure"]["id"] == epi_data.exposure.id
        assert data["study_population"]["id"] == epi_data.study_population.id
        assert data["outcome"] is None
        assert [g["name"] for g in data["groups"]] == ["Low", "High"]

    def test_create_for_population(self, epi_data, epi_roles, make_client):
        body = comparison_set_payload(epi_data, exposure=epi_data.exposure.id)
        resp = _post(make_client(epi_roles.team, api=True), "set", body)
        assert resp.status_code == 201, resp.content
        created = models.ComparisonSet.objects.get(id=resp.json()["id"])
        assert created.study_population == epi_data.study_population
        assert created.exposure == epi_data.exposure
        assert created.outcome is None

    def test_create_for_outcome(self, epi_data, epi_roles, make_client):
        body = {"name": "Outcome set", "outcome": epi_data.outcome.id}
        client = make_client(epi_roles.team, api=True)
        resp = _post(client, "set", body)
        assert resp.status_code == 201, resp.content
        created = models.ComparisonSet.objects.get(id=resp.json()["id"])
        assert created.outcome == epi_data.outcome
        assert created.study_population is None

        body["exposure"] = epi_data.exposure.id
        assert _post(client, "set", body).status_code == 201

    @pytest.mark.parametrize(
        "body",
        [
            {"name": "none"},
            {"name": "both", "study_population": "SP", "outcome": "OUTCOME"},
            {"name": "other exposure", "study_population": "SP", "exposure": "OTHER_EXPOSURE"},
            {"name": "other exposure", "outcome": "OUTCOME", "exposure": "OTHER_EXPOSURE"},
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, unpublished, body, make_client):
        other_exposure = baker.make("epi.Exposure", study_population=unpublished.study_population)
        lookup = {
            "SP": epi_data.study_population.id,
            "OUTCOME": epi_data.outcome.id,
            "OTHER_EXPOSURE": other_exposure.id,
        }
        body = {k: lookup.get(v, v) for k, v in body.items()}
        n = models.ComparisonSet.objects.count()
        resp = _post(make_client(epi_roles.team, api=True), "set", body)
        assert resp.status_code == 400
        assert models.ComparisonSet.objects.count() == n

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        client = make_client(epi_roles.team, api=True)
        body = comparison_set_payload(epi_data, study_population=foreign.study_population.id)
        assert _post(client, "set", body).status_code == 403
        body = {"name": "other", "outcome": foreign.outcome.id}
        assert _post(client, "set", body).status_code == 403

    def test_update_validation(self, epi_data, epi_roles, unpublished, make_client):
        item = epi_data.comparison_set
        client = make_client(epi_roles.team, api=True)
        other_exposure = baker.make("epi.Exposure", study_population=unpublished.study_population)

        # exactly one of study population and outcome must be set
        resp = _patch(client, "set", item, {"outcome": epi_data.outcome.id})
        assert resp.status_code == 400
        assert "but not both" in resp.json()["non_field_errors"][0]

        # related objects must be from the same study
        resp = _patch(client, "set", item, {"study_population": unpublished.study_population.id})
        assert resp.status_code == 400
        assert "not study" in resp.json()["non_field_errors"][0]
        resp = _patch(client, "set", item, {"exposure": other_exposure.id})
        assert resp.status_code == 400
        assert "not in study" in resp.json()["non_field_errors"][0]

        outcome_set = baker.make(
            "epi.ComparisonSet", study_population=None, outcome=epi_data.outcome
        )
        resp = _patch(client, "set", outcome_set, {"outcome": unpublished.outcome.id})
        assert resp.status_code == 400
        assert "not in study" in resp.json()["non_field_errors"][0]

    def test_update(self, epi_data, epi_roles, make_client):
        item = epi_data.comparison_set
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "set",
            item,
            {
                "name": "Renamed",
                "exposure": epi_data.exposure.id,
                "study_population": epi_data.study_population.id,
            },
        )
        assert resp.status_code == 200, resp.content
        item.refresh_from_db()
        assert item.name == "Renamed"

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "set",
            epi_data.comparison_set,
            {"study_population": foreign.study_population.id},
        )
        # validation (different study) is checked before permissions
        assert resp.status_code == 400


@pytest.mark.django_db
class TestGroup:
    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:group-detail", args=(epi_data.group_1.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Low"
        assert data["sex"] == "Male and Female"
        assert [e["name"] for e in data["ethnicities"]] == ["Ethnicity 1"]
        assert [d["description"] for d in data["descriptions"]] == ["Age"]
        assert data["descriptions"][0]["mean_type"] == "mean"

    def test_create_ethnicities(self, epi_data, epi_roles, make_client):
        other = baker.make("epi.Ethnicity", name="Ethnicity 2")
        client = make_client(epi_roles.team, api=True)
        body = group_payload(epi_data, ethnicities=["Ethnicity 1", other.id], sex="Female")
        resp = _post(client, "group", body)
        assert resp.status_code == 201, resp.content
        created = models.Group.objects.get(id=resp.json()["id"])
        assert created.sex == "F"
        assert set(created.ethnicities.all()) == {epi_data.ethnicity, other}

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({"sex": "unknown"}, {"sex"}),
            ({"ethnicities": ["Unknown"]}, {"ethnicities"}),
            ({"ethnicities": "Ethnicity 1"}, {"ethnicities"}),
            ({"comparison_set": 999999}, {"comparison_set"}),
            ({"group_id": "text"}, {"group_id"}),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, body, keys, make_client):
        resp = _post(
            make_client(epi_roles.team, api=True), "group", group_payload(epi_data, **body)
        )
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        body = group_payload(epi_data, comparison_set=foreign.comparison_set.id)
        assert _post(make_client(epi_roles.team, api=True), "group", body).status_code == 403

    def test_update_ethnicities(self, epi_data, epi_roles, make_client):
        client = make_client(epi_roles.team, api=True)
        resp = _patch(client, "group", epi_data.group_1, {"ethnicities": []})
        assert resp.status_code == 200
        assert epi_data.group_1.ethnicities.count() == 0

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "group",
            epi_data.group_1,
            {"comparison_set": foreign.comparison_set.id},
        )
        assert resp.status_code == 403


@pytest.mark.django_db
class TestGroupNumericalDescriptions:
    def test_retrieve_content(self, epi_data, epi_roles, make_client):
        url = reverse("epi:api:numerical-descriptions-detail", args=(epi_data.description.id,))
        data = make_client(epi_roles.reviewer, api=True).get(url).json()
        assert data["description"] == "Age"
        assert data["mean"] == 40.0
        assert data["mean_type"] == "mean"
        assert data["variance_type"] == "SD"
        assert data["upper_type"] == "---"

    def test_create_lookup(self, epi_data, epi_roles, make_client):
        body = numerical_description_payload(epi_data, mean_type=3, lower=1.5, upper=9.5)
        resp = _post(make_client(epi_roles.team, api=True), "numerical-descriptions", body)
        assert resp.status_code == 201, resp.content
        created = models.GroupNumericalDescriptions.objects.get(id=resp.json()["id"])
        assert created.mean_type == 3
        assert created.lower_type == 1
        assert created.group == epi_data.group_2

    @pytest.mark.parametrize(
        ("body", "keys"),
        [
            ({"mean_type": "unknown"}, {"mean_type"}),
            ({"variance_type": "unknown"}, {"variance_type"}),
            ({"lower_type": "unknown"}, {"lower_type"}),
            ({"upper_type": "unknown"}, {"upper_type"}),
            ({"group": 999999}, {"group"}),
            ({"mean": "text"}, {"mean"}),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, body, keys, make_client):
        body = numerical_description_payload(epi_data, **body)
        resp = _post(make_client(epi_roles.team, api=True), "numerical-descriptions", body)
        assert resp.status_code == 400
        assert keys <= set(resp.json())

    def test_create_other_assessment_denied(self, epi_data, epi_roles, foreign, make_client):
        body = numerical_description_payload(epi_data, group=foreign.group.id)
        resp = _post(make_client(epi_roles.team, api=True), "numerical-descriptions", body)
        assert resp.status_code == 403

    def test_update_move_to_other_assessment_denied(
        self, epi_data, epi_roles, foreign, make_client
    ):
        resp = _patch(
            make_client(epi_roles.team, api=True),
            "numerical-descriptions",
            epi_data.description,
            {"group": foreign.group.id},
        )
        assert resp.status_code == 403


CLEANUP = [
    pytest.param(
        "outcome-cleanup", models.Outcome, lambda d: d.outcome, "name", "effect", id="outcome"
    ),
    pytest.param(
        "studypopulation-cleanup",
        models.StudyPopulation,
        lambda d: d.study_population,
        "name",
        "source",
        id="study-population",
    ),
    pytest.param(
        "exposure-cleanup",
        models.Exposure,
        lambda d: d.exposure,
        "analytical_method",
        "metric_description",
        id="exposure",
    ),
]
CLEANUP_ARGS = "basename,model,getter,field,other_field"


@pytest.mark.django_db
class TestCleanupViewSets:
    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    def test_list(
        self, epi_data, epi_roles, basename, model, getter, field, other_field, make_client
    ):
        item = getter(epi_data)
        url = reverse(f"epi:api:{basename}-list")
        query = {"assessment_id": epi_data.assessment.id}

        # team members or higher only
        for user in (None, epi_roles.other, epi_roles.reviewer):
            assert make_client(user, api=True).get(url, query).status_code == 403

        for user in (epi_roles.team, epi_roles.pm, epi_roles.admin):
            resp = make_client(user, api=True).get(url, query)
            assert resp.status_code == 200
            # not paginated
            (row,) = resp.json()
            assert row["id"] == item.id
            assert row["study_short_citation"] == "Foo et al. 2020"
            assert row[field] == getattr(item, field)

    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    def test_list_filtering(
        self, epi_data, epi_roles, foreign, basename, model, getter, field, other_field, make_client
    ):
        url = reverse(f"epi:api:{basename}-list")
        client = make_client(epi_roles.admin, api=True)

        # other assessments are not included
        assert client.get(url, {"assessment_id": foreign.study.assessment_id}).json() != []
        other = baker.make("assessment.Assessment")
        assert client.get(url, {"assessment_id": other.id}).json() == []

        # assessment is required
        assert client.get(url).status_code == 400
        assert client.get(url, {"assessment_id": 999999}).status_code == 400

        # dynamic fields
        resp = client.get(url, {"assessment_id": epi_data.assessment.id, "fields": field})
        row = resp.json()[0]
        assert field in row
        assert "study_short_citation" not in row

    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    def test_fields(
        self, epi_data, epi_roles, basename, model, getter, field, other_field, make_client
    ):
        url = reverse(f"epi:api:{basename}-fields")
        query = {"assessment_id": epi_data.assessment.id}
        assert make_client(epi_roles.reviewer, api=True).get(url, query).status_code == 403
        resp = make_client(epi_roles.team, api=True).get(url, query)
        assert resp.status_code == 200
        assert resp.json()["text_cleanup_fields"] == list(model.TEXT_CLEANUP_FIELDS)
        assert resp.json()["term_field_mapping"] == {}

    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_bulk_update(
        self, epi_data, epi_roles, basename, model, getter, field, other_field, role, make_client
    ):
        item = getter(epi_data)
        url = reverse(f"epi:api:{basename}-list")
        query = {"assessment_id": epi_data.assessment.id, "ids": item.id}
        resp = make_client(getattr(epi_roles, role), api=True).patch(
            url, {field: "updated"}, format="json", query_params=query, headers=BULK
        )
        assert resp.status_code == 204, resp.content
        item.refresh_from_db()
        assert getattr(item, field) == "updated"
        assert _log_exists("Updated", item)

    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    def test_bulk_update_only_selected(
        self,
        epi_data,
        epi_roles,
        unpublished,
        basename,
        model,
        getter,
        field,
        other_field,
        make_client,
    ):
        item = getter(epi_data)
        before = getattr(item, other_field)
        url = f"{reverse(f'epi:api:{basename}-list')}?assessment_id={epi_data.assessment.id}&ids={item.id}"
        resp = make_client(epi_roles.team, api=True).patch(
            url, {field: "updated"}, format="json", headers=BULK
        )
        assert resp.status_code == 204
        item.refresh_from_db()
        assert getattr(item, other_field) == before
        assert not model.objects.filter(**{field: "updated"}).exclude(id=item.id).exists()

    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    def test_bulk_update_denied(
        self, epi_data, epi_roles, basename, model, getter, field, other_field, make_client
    ):
        item = getter(epi_data)
        before = getattr(item, field)
        url = f"{reverse(f'epi:api:{basename}-list')}?assessment_id={epi_data.assessment.id}&ids={item.id}"
        for user in (None, epi_roles.other, epi_roles.reviewer):
            resp = make_client(user, api=True).patch(
                url, {field: "nope"}, format="json", headers=BULK
            )
            assert resp.status_code == 403
        item.refresh_from_db()
        assert getattr(item, field) == before

    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    def test_bulk_update_requires_header(
        self, epi_data, epi_roles, basename, model, getter, field, other_field, make_client
    ):
        item = getter(epi_data)
        url = f"{reverse(f'epi:api:{basename}-list')}?assessment_id={epi_data.assessment.id}&ids={item.id}"
        resp = make_client(epi_roles.team, api=True).patch(url, {field: "nope"}, format="json")
        assert resp.status_code == 400
        item.refresh_from_db()
        assert getattr(item, field) != "nope"

    @pytest.mark.parametrize(CLEANUP_ARGS, CLEANUP)
    def test_bulk_update_other_assessment_ids(
        self, epi_data, epi_roles, foreign, basename, model, getter, field, other_field, make_client
    ):
        # ids from another assessment cannot be modified
        other_item = getter(foreign)
        url = f"{reverse(f'epi:api:{basename}-list')}?assessment_id={epi_data.assessment.id}&ids={other_item.id}"
        resp = make_client(epi_roles.team, api=True).patch(
            url, {field: "nope"}, format="json", headers=BULK
        )
        assert resp.status_code == 403
        other_item.refresh_from_db()
        assert getattr(other_item, field) != "nope"
