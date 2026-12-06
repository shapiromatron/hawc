import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.assessment.models import Log
from hawc.apps.common.renderers import BinaryXlsxDataFormat
from hawc.apps.epiv2 import models

from .data import api_payload

JSON = "?format=json"

CHILDREN = [
    ("chemical", "chemical", models.Chemical, "name"),
    ("exposure", "exposure", models.Exposure, "name"),
    ("exposure-level", "exposure_level", models.ExposureLevel, "name"),
    ("outcome", "outcome", models.Outcome, "endpoint"),
    ("adjustment-factor", "factors", models.AdjustmentFactor, "name"),
    ("data-extraction", "data_extraction", models.DataExtraction, "effect_estimate"),
]
CHILD_IDS = [c[0] for c in CHILDREN]


def _results(resp) -> list[dict]:
    """Rows from a paginated list response."""
    assert resp.status_code == 200
    return resp.json()["results"]


@pytest.fixture
def unpublished(epiv2_data):
    """An unpublished study in the same assessment, with a design and data extraction."""
    study = baker.make("study.Study", assessment=epiv2_data.assessment, epi=True, published=False)
    design = baker.make("epiv2.Design", study=study, age_profile=[], summary="Unpublished")
    outcome = baker.make("epiv2.Outcome", design=design)
    level = baker.make(
        "epiv2.ExposureLevel",
        design=design,
        chemical__design=design,
        exposure_measurement__design=design,
    )
    extraction = baker.make(
        "epiv2.DataExtraction", design=design, outcome=outcome, exposure_level=level
    )
    return extraction


@pytest.mark.django_db
class TestEpiAssessmentViewSet:
    @pytest.mark.parametrize("name", ["export", "study-export"])
    def test_json_exports(self, epiv2_data, epiv2_roles, unpublished, name, make_client):
        url = reverse(f"epiv2:api:assessment-{name}", args=(epiv2_data.assessment.id,)) + JSON

        # private assessment; non-members cannot view
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(epiv2_roles.other, api=True).get(url).status_code == 403

        # only published content by default
        for user in (epiv2_roles.reviewer, epiv2_roles.team, epiv2_roles.pm):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            assert len(resp.json()) == 1

        # team members can request unpublished data
        for user in (epiv2_roles.team, epiv2_roles.pm):
            resp = make_client(user, api=True).get(url + "&unpublished=true")
            assert resp.status_code == 200
            assert len(resp.json()) == 2

        # reviewers cannot
        resp = make_client(epiv2_roles.reviewer, api=True).get(url + "&unpublished=true")
        assert resp.status_code == 403

    def test_export_content(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:assessment-export", args=(epiv2_data.assessment.id,)) + JSON
        (row,) = make_client(epiv2_roles.pm, api=True).get(url).json()
        assert row["design-summary"] == "Population 1"
        assert row["chemical-name"] == "BPA"
        assert row["outcome-endpoint"] == "Systolic"
        assert row["data_extraction-effect_estimate"] == 1.2

    def test_export_study_filter(self, epiv2_data, epiv2_roles, unpublished, make_client):
        client = make_client(epiv2_roles.pm, api=True)
        url = reverse("epiv2:api:assessment-export", args=(epiv2_data.assessment.id,))
        query = {"format": "json", "unpublished": "true"}
        study_id = unpublished.design.study_id
        resp = client.get(url, {**query, "study_ids": study_id})
        assert [r["study-id"] for r in resp.json()] == [study_id]
        resp = client.get(url, {**query, "study_ids": f"{study_id},{epiv2_data.study.id}"})
        assert len(resp.json()) == 2
        # non-matching studies
        other = baker.make("study.Study", assessment=epiv2_data.assessment)
        assert client.get(url, {**query, "study_ids": other.id}).json() == []

    def test_study_export_content(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:assessment-study-export", args=(epiv2_data.assessment.id,)) + JSON
        (row,) = make_client(epiv2_roles.pm, api=True).get(url).json()
        assert row["study_id"] == epiv2_data.study.id
        assert row["design_summary"] == "Population 1"
        assert row["chemical_name"] == "BPA"

    def test_study_export_excludes_non_epi_studies(self, epiv2_data, epiv2_roles, make_client):
        baker.make("study.Study", assessment=epiv2_data.assessment, epi=False, published=True)
        url = reverse("epiv2:api:assessment-study-export", args=(epiv2_data.assessment.id,)) + JSON
        assert len(make_client(epiv2_roles.pm, api=True).get(url).json()) == 1

    def test_tabular_export(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:assessment-tabular-export", args=(epiv2_data.assessment.id,))
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(epiv2_roles.other, api=True).get(url).status_code == 403

        for user in (epiv2_roles.reviewer, epiv2_roles.team, epiv2_roles.pm):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            assert isinstance(resp.data, BinaryXlsxDataFormat)

        # published only; unpublished data can be requested by team members
        resp = make_client(epiv2_roles.team, api=True).get(url + "?unpublished=true")
        assert resp.status_code == 200
        resp = make_client(epiv2_roles.reviewer, api=True).get(url + "?unpublished=true")
        assert resp.status_code == 403


@pytest.mark.django_db
class TestMetadataViewSet:
    def test_list(self, epiv2_data, make_client):
        resp = make_client(api=True).get(reverse("epiv2:api:metadata-list"))
        assert resp.status_code == 200
        assert "design" in resp.json()
        assert "data_extraction" in resp.json()


@pytest.mark.django_db
class TestDesignViewSet:
    def test_list_requires_assessment(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:design-list")
        resp = make_client(epiv2_roles.pm, api=True).get(url)
        assert resp.status_code == 400

    def test_list_and_retrieve_permissions(self, epiv2_data, epiv2_roles, make_client):
        list_url = reverse("epiv2:api:design-list") + f"?assessment_id={epiv2_data.assessment.id}"
        detail_url = reverse("epiv2:api:design-detail", args=(epiv2_data.design.id,))
        for user in (epiv2_roles.reviewer, epiv2_roles.team, epiv2_roles.pm, epiv2_roles.admin):
            client = make_client(user, api=True)
            assert [d["id"] for d in _results(client.get(list_url))] == [epiv2_data.design.id]
            assert client.get(detail_url).status_code == 200
        for user in (None, epiv2_roles.other):
            client = make_client(user, api=True)
            assert client.get(list_url).status_code == 403
            assert client.get(detail_url).status_code == 403

    def test_retrieve_content(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:design-detail", args=(epiv2_data.design.id,))
        data = make_client(epiv2_roles.reviewer, api=True).get(url).json()
        assert data["study_design"] == "Cohort"
        assert data["chemicals"][0]["name"] == "BPA"
        assert data["data_extractions"][0]["outcome"]["endpoint"] == "Systolic"

    def test_filter_by_study(self, epiv2_data, epiv2_roles, make_client):
        other = baker.make("study.Study", assessment=epiv2_data.assessment, epi=True)
        baker.make("epiv2.Design", study=other, age_profile=[])
        url = reverse("epiv2:api:design-list") + f"?assessment_id={epiv2_data.assessment.id}"
        client = make_client(epiv2_roles.pm, api=True)
        assert len(_results(client.get(url))) == 2
        resp = client.get(url + f"&study={epiv2_data.study.id}")
        assert [d["id"] for d in _results(resp)] == [epiv2_data.design.id]

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_create(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:api:design-list")
        client = make_client(getattr(epiv2_roles, role), api=True)
        resp = client.post(url, api_payload(epiv2_data, "design"), format="json")
        assert resp.status_code == 201, resp.content
        design = models.Design.objects.get(id=resp.json()["id"])
        assert design.study == epiv2_data.study
        assert [c.code for c in design.countries.all()] == ["US"]
        assert Log.objects.filter(
            assessment=epiv2_data.assessment, message__startswith="Created"
        ).exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_create_denied(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:api:design-list")
        client = make_client(getattr(epiv2_roles, role) if role else None, api=True)
        n = models.Design.objects.count()
        resp = client.post(url, api_payload(epiv2_data, "design"), format="json")
        assert resp.status_code == 403
        assert models.Design.objects.count() == n

    def test_create_invalid(self, epiv2_data, epiv2_roles, make_client):
        client = make_client(epiv2_roles.team, api=True)
        resp = client.post(
            reverse("epiv2:api:design-list"),
            api_payload(epiv2_data, "design", study_design="bad"),
            format="json",
        )
        assert resp.status_code == 400
        assert "study_design" in resp.json()

    def test_create_in_other_assessment_denied(self, epiv2_data, epiv2_roles, make_client):
        # team member of one assessment cannot create in another
        other = baker.make("study.Study", epi=True)
        data = api_payload(epiv2_data, "design", study_id=other.id)
        resp = make_client(epiv2_roles.team, api=True).post(
            reverse("epiv2:api:design-list"), data, format="json"
        )
        assert resp.status_code == 403

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_update(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:api:design-detail", args=(epiv2_data.design.id,))
        client = make_client(getattr(epiv2_roles, role), api=True)
        resp = client.patch(url, {"summary": f"by {role}"}, format="json")
        assert resp.status_code == 200, resp.content
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == f"by {role}"
        assert [c.code for c in epiv2_data.design.countries.all()] == ["US"]
        assert Log.objects.filter(
            assessment=epiv2_data.assessment, message__startswith="Updated"
        ).exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_update_denied(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:api:design-detail", args=(epiv2_data.design.id,))
        client = make_client(getattr(epiv2_roles, role) if role else None, api=True)
        assert client.patch(url, {"summary": "nope"}, format="json").status_code == 403
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "Population 1"

    def test_put_not_allowed(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:design-detail", args=(epiv2_data.design.id,))
        resp = make_client(epiv2_roles.pm, api=True).put(
            url, api_payload(epiv2_data, "design"), format="json"
        )
        assert resp.status_code == 405

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_delete(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:api:design-detail", args=(epiv2_data.design.id,))
        resp = make_client(getattr(epiv2_roles, role), api=True).delete(url)
        assert resp.status_code == 204
        assert not models.Design.objects.filter(id=epiv2_data.design.id).exists()
        assert Log.objects.filter(
            assessment=epiv2_data.assessment, message__startswith="Deleted"
        ).exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_delete_denied(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:api:design-detail", args=(epiv2_data.design.id,))
        client = make_client(getattr(epiv2_roles, role) if role else None, api=True)
        assert client.delete(url).status_code == 403
        assert models.Design.objects.filter(id=epiv2_data.design.id).exists()


@pytest.mark.django_db
class TestChildViewSets:
    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    def test_list_and_retrieve(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client
    ):
        item = getattr(epiv2_data, attr)
        list_url = reverse(f"epiv2:api:{basename}-list")
        list_url += f"?assessment_id={epiv2_data.assessment.id}"
        detail_url = reverse(f"epiv2:api:{basename}-detail", args=(item.id,))
        resp = make_client(epiv2_roles.reviewer, api=True).get(list_url)
        assert [row["id"] for row in _results(resp)] == [item.id]
        assert make_client(epiv2_roles.reviewer, api=True).get(detail_url).status_code == 200
        for user in (None, epiv2_roles.other):
            client = make_client(user, api=True)
            assert client.get(list_url).status_code == 403
            assert client.get(detail_url).status_code == 403

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    def test_other_assessment_not_listed(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client
    ):
        other = baker.make("assessment.Assessment")
        url = reverse(f"epiv2:api:{basename}-list") + f"?assessment_id={other.id}"
        assert _results(make_client(epiv2_roles.admin, api=True).get(url)) == []

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_create(self, epiv2_data, epiv2_roles, basename, attr, model, field, role, make_client):
        url = reverse(f"epiv2:api:{basename}-list")
        client = make_client(getattr(epiv2_roles, role), api=True)
        n = model.objects.count()
        resp = client.post(url, api_payload(epiv2_data, basename), format="json")
        assert resp.status_code == 201, resp.content
        assert model.objects.count() == n + 1
        assert model.objects.get(id=resp.json()["id"]).design == epiv2_data.design

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_create_denied(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, role, make_client
    ):
        url = reverse(f"epiv2:api:{basename}-list")
        client = make_client(getattr(epiv2_roles, role) if role else None, api=True)
        n = model.objects.count()
        resp = client.post(url, api_payload(epiv2_data, basename), format="json")
        assert resp.status_code == 403
        assert model.objects.count() == n

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    def test_create_invalid(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client
    ):
        url = reverse(f"epiv2:api:{basename}-list")
        resp = make_client(epiv2_roles.team, api=True).post(url, {}, format="json")
        assert resp.status_code == 400
        assert "design" in resp.json()

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    def test_update(self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client):
        item = getattr(epiv2_data, attr)
        url = reverse(f"epiv2:api:{basename}-detail", args=(item.id,))
        value = 9.5 if field == "effect_estimate" else "updated"
        resp = make_client(epiv2_roles.team, api=True).patch(url, {field: value}, format="json")
        assert resp.status_code == 200, resp.content
        item.refresh_from_db()
        assert getattr(item, field) == value

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_update_denied(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, role, make_client
    ):
        item = getattr(epiv2_data, attr)
        before = getattr(item, field)
        url = reverse(f"epiv2:api:{basename}-detail", args=(item.id,))
        value = 9.5 if field == "effect_estimate" else "updated"
        client = make_client(getattr(epiv2_roles, role) if role else None, api=True)
        assert client.patch(url, {field: value}, format="json").status_code == 403
        item.refresh_from_db()
        assert getattr(item, field) == before

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    def test_delete(self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client):
        item = getattr(epiv2_data, attr)
        url = reverse(f"epiv2:api:{basename}-detail", args=(item.id,))
        assert make_client(epiv2_roles.team, api=True).delete(url).status_code == 204
        assert not model.objects.filter(id=item.id).exists()

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CHILDREN, ids=CHILD_IDS)
    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_delete_denied(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, role, make_client
    ):
        item = getattr(epiv2_data, attr)
        url = reverse(f"epiv2:api:{basename}-detail", args=(item.id,))
        client = make_client(getattr(epiv2_roles, role) if role else None, api=True)
        assert client.delete(url).status_code == 403
        assert model.objects.filter(id=item.id).exists()


@pytest.mark.django_db
class TestExposureLevelRelations:
    def test_create_chemical_from_other_design(self, epiv2_data, epiv2_roles, make_client):
        other = baker.make("epiv2.Design", study=epiv2_data.study, age_profile=[])
        chemical = baker.make("epiv2.Chemical", design=other)
        data = api_payload(epiv2_data, "exposure-level", chemical_id=chemical.id)
        resp = make_client(epiv2_roles.team, api=True).post(
            reverse("epiv2:api:exposure-level-list"), data, format="json"
        )
        assert resp.status_code == 400
        assert "chemical_id" in resp.json()

    def test_update_relation_other_design(self, epiv2_data, epiv2_roles, make_client):
        other = baker.make("epiv2.Design", study=epiv2_data.study, age_profile=[])
        exposure = baker.make("epiv2.Exposure", design=other)
        url = reverse("epiv2:api:exposure-level-detail", args=(epiv2_data.exposure_level.id,))
        resp = make_client(epiv2_roles.team, api=True).patch(
            url, {"exposure_measurement_id": exposure.id}, format="json"
        )
        assert resp.status_code == 400

    def test_data_extraction_clear_factors(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:data-extraction-detail", args=(epiv2_data.data_extraction.id,))
        resp = make_client(epiv2_roles.team, api=True).patch(
            url, {"factors_id": None}, format="json"
        )
        assert resp.status_code == 200, resp.content
        epiv2_data.data_extraction.refresh_from_db()
        assert epiv2_data.data_extraction.factors is None

    def test_data_extraction_list_content(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:data-extraction-list")
        url += f"?assessment_id={epiv2_data.assessment.id}"
        (row,) = _results(make_client(epiv2_roles.reviewer, api=True).get(url))
        assert row["outcome"]["endpoint"] == "Systolic"
        assert row["exposure_level"]["chemical"]["name"] == "BPA"
        assert row["factors"]["name"] == "Set A"


@pytest.mark.django_db
class TestCleanupViewSets:
    CLEANUP = [
        ("design", "design", models.Design, "summary"),
        ("chemical", "chemical", models.Chemical, "name"),
        ("exposure", "exposure", models.Exposure, "name"),
        ("exposure-level", "exposure_level", models.ExposureLevel, "name"),
        ("outcome", "outcome", models.Outcome, "endpoint"),
        ("adjustment-factor", "factors", models.AdjustmentFactor, "name"),
        ("data-extraction", "data_extraction", models.DataExtraction, "units"),
    ]

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CLEANUP)
    def test_list_and_fields(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client
    ):
        item = getattr(epiv2_data, attr)
        list_url = reverse(f"epiv2:api:{basename}-cleanup-list")
        query = f"?assessment_id={epiv2_data.assessment.id}"

        # team members or higher only
        assert make_client(api=True).get(list_url + query).status_code == 403
        assert make_client(epiv2_roles.reviewer, api=True).get(list_url + query).status_code == 403

        resp = make_client(epiv2_roles.team, api=True).get(list_url + query)
        assert resp.status_code == 200
        (row,) = resp.json()
        assert row["id"] == item.id
        assert row["study_short_citation"] == "Foo et al. 2020"

        # other assessments are not included
        other = baker.make("assessment.Assessment")
        client = make_client(epiv2_roles.admin, api=True)
        assert client.get(f"{list_url}?assessment_id={other.id}").json() == []

        resp = make_client(epiv2_roles.team, api=True).get(
            reverse(f"epiv2:api:{basename}-cleanup-fields") + query
        )
        assert resp.status_code == 200
        assert resp.json()["text_cleanup_fields"] == list(model.TEXT_CLEANUP_FIELDS)

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CLEANUP)
    def test_bulk_update(self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client):
        item = getattr(epiv2_data, attr)
        url = reverse(f"epiv2:api:{basename}-cleanup-list")
        url += f"?assessment_id={epiv2_data.assessment.id}&ids={item.id}"
        client = make_client(epiv2_roles.team, api=True)
        resp = client.patch(
            url, {field: "updated"}, format="json", headers={"X-CUSTOM-BULK-OPERATION": "1"}
        )
        assert resp.status_code == 204
        item.refresh_from_db()
        assert getattr(item, field) == "updated"

    @pytest.mark.parametrize(("basename", "attr", "model", "field"), CLEANUP)
    def test_bulk_update_denied(
        self, epiv2_data, epiv2_roles, basename, attr, model, field, make_client
    ):
        item = getattr(epiv2_data, attr)
        before = getattr(item, field)
        url = reverse(f"epiv2:api:{basename}-cleanup-list")
        url += f"?assessment_id={epiv2_data.assessment.id}&ids={item.id}"
        client = make_client(epiv2_roles.reviewer, api=True)
        resp = client.patch(
            url, {field: "updated"}, format="json", headers={"X-CUSTOM-BULK-OPERATION": "1"}
        )
        assert resp.status_code == 403
        item.refresh_from_db()
        assert getattr(item, field) == before
