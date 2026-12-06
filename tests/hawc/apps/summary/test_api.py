from io import BytesIO

import pytest
from django.urls import reverse
from docx import Document
from model_bakery import baker

from hawc.apps.summary import constants, models
from hawc.apps.summary.constants import StudyType, VisualType
from hawc.tools.tables.set.constants import DataSourceChoices

JSON = "?format=json"


def visual_payload(summary_data, **kw) -> dict:
    payload = dict(
        assessment=summary_data.assessment.id,
        title="New visual",
        slug="new-visual",
        visual_type=VisualType.PRISMA,
        evidence_type=StudyType.OTHER,
        settings={},
        prefilters={},
        caption="",
        published=True,
    )
    payload.update(kw)
    return payload


def table_payload(summary_data, **kw) -> dict:
    payload = dict(
        assessment=summary_data.assessment.id,
        title="New table",
        slug="new-table",
        table_type=constants.TableType.GENERIC,
        content=summary_data.table.content,
        caption="",
        published=True,
    )
    payload.update(kw)
    return payload


@pytest.mark.django_db
class TestHeatmapDatasets:
    def url(self, summary_data):
        return reverse(
            "summary:api:assessment-heatmap-datasets", args=(summary_data.assessment.id,)
        )

    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.get(self.url(summary_data))
        assert resp.status_code == 200
        expected = models.Visual.get_heatmap_datasets(summary_data.assessment).model_dump()
        assert resp.json() == expected
        assert resp.json()["datasets"][0]["type"] == "Literature"

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(self.url(summary_data)).status_code == 403


@pytest.mark.django_db
class TestAssessmentJsonData:
    def url(self, summary_data):
        return reverse("summary:api:assessment-json-data", args=(summary_data.assessment.id,))

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.post(
            self.url(summary_data), {"visual_type": VisualType.PRISMA}, format="json"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["references"] == [summary_data.study.id, summary_data.reference.id]
        assert {"reference_tag_pairs", "searches", "tags", "reference_detail_url"} <= set(data)

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        resp = client.post(
            self.url(summary_data), {"visual_type": VisualType.PRISMA}, format="json"
        )
        assert resp.status_code == 403
        assert client.get(self.url(summary_data)).status_code in (403, 405)

    def test_other_visual_types(self, summary_data, summary_roles, make_client):
        # types which don't require data return an empty response
        client = make_client(summary_roles.team, api=True)
        resp = client.post(
            self.url(summary_data), {"visual_type": VisualType.PLOTLY}, format="json"
        )
        assert resp.status_code == 200
        assert resp.json() == {}

    @pytest.mark.parametrize("value", [None, "nope", 99, -1])
    def test_invalid_visual_type(self, summary_data, summary_roles, value, make_client):
        client = make_client(summary_roles.team, api=True)
        data = {} if value is None else {"visual_type": value}
        assert client.post(self.url(summary_data), data, format="json").status_code == 400

    def test_crossview(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.team, api=True)
        data = {
            "visual_type": VisualType.BIOASSAY_CROSSVIEW,
            "dose_units": summary_data.bioassay.dose_units.id,
            "settings": '{"a": 1}',
            "prefilters-published_only": "on",
        }
        resp = client.post(self.url(summary_data), data)
        assert resp.status_code == 200, resp.content
        payload = resp.json()
        assert payload["title"] == "zzz-zzz"
        assert payload["slug"] == "zzz-zzz"
        assert payload["visual_type"] == "animal bioassay endpoint crossview"
        assert {e["id"] for e in payload["endpoints"]} == {
            e.id for e in summary_data.bioassay.animal_group.endpoints.all()
        }
        # data are not saved
        assert not models.Visual.objects.filter(slug="zzz-zzz").exists()

    def test_crossview_invalid(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.team, api=True)
        resp = client.post(self.url(summary_data), {"visual_type": VisualType.BIOASSAY_CROSSVIEW})
        assert resp.status_code == 400
        assert "dose_units" in resp.json()

    @pytest.mark.parametrize("visual_type", [VisualType.ROB_HEATMAP, VisualType.ROB_BARCHART])
    def test_rob(self, summary_data, summary_roles, visual_type, make_client):
        client = make_client(summary_roles.team, api=True)
        data = {
            "visual_type": visual_type,
            "evidence_type": StudyType.BIOASSAY,
            "settings": '{"included_metrics": []}',
            "prefilters-published_only": "on",
        }
        resp = client.post(self.url(summary_data), data)
        assert resp.status_code == 200, resp.content
        payload = resp.json()
        assert payload["rob_settings"]["assessment_id"] == summary_data.assessment.id
        assert [s["id"] for s in payload["studies"]] == [summary_data.study.id]

    def test_rob_invalid(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.team, api=True)
        data = {"visual_type": VisualType.ROB_HEATMAP, "evidence_type": StudyType.BIOASSAY}
        resp = client.post(self.url(summary_data), data)
        assert resp.status_code == 400
        assert "settings" in resp.json()

    @pytest.mark.parametrize("evidence_type", [None, "nope", 99])
    def test_rob_invalid_evidence_type(
        self, summary_data, summary_roles, evidence_type, make_client
    ):
        client = make_client(summary_roles.team, api=True)
        data = {"visual_type": VisualType.ROB_HEATMAP}
        if evidence_type is not None:
            data["evidence_type"] = evidence_type
        assert client.post(self.url(summary_data), data).status_code == 400


@pytest.mark.django_db
class TestVisualViewSetList:
    def url(self, summary_data):
        return reverse("summary:api:visual-list") + f"?assessment_id={summary_data.assessment.id}"

    @pytest.fixture
    def visuals(self, summary_data, make_visual):
        return (
            make_visual(VisualType.PRISMA),
            make_visual(VisualType.PLOTLY, published=False),
        )

    def test_list_by_role(self, summary_data, summary_roles, visuals, make_client):
        published, unpublished = visuals

        # all members see everything
        for role in ("admin", "pm", "team", "reviewer"):
            resp = make_client(getattr(summary_roles, role), api=True).get(self.url(summary_data))
            assert resp.status_code == 200
            assert {v["id"] for v in resp.json()} == {published.id, unpublished.id}

    @pytest.mark.parametrize("role", [None, "other"])
    def test_list_denied(self, summary_data, summary_roles, visuals, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(self.url(summary_data)).status_code == 403

    def test_list_public(self, summary_data, summary_roles, visuals, make_client):
        # non-members can see published visuals in public assessments
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        for user in (None, summary_roles.other):
            resp = make_client(user, api=True).get(self.url(summary_data))
            assert resp.status_code == 200
            assert [v["id"] for v in resp.json()] == [visuals[0].id]

    def test_list_content(self, summary_data, summary_roles, visuals, make_client):
        resp = make_client(summary_roles.pm, api=True).get(self.url(summary_data))
        row = next(v for v in resp.json() if v["id"] == visuals[0].id)
        assert row["url"] == visuals[0].get_absolute_url()
        assert row["data_url"] == visuals[0].get_data_url()
        assert row["visual_type"] == "PRISMA"
        assert "endpoints" not in row

    def test_list_other_assessment(self, summary_data, summary_roles, visuals, make_client):
        other = baker.make("assessment.Assessment")
        baker.make("summary.Visual", assessment=other, settings={})
        resp = make_client(summary_roles.admin, api=True).get(self.url(summary_data))
        assert len(resp.json()) == 2

    def test_list_requires_assessment(self, summary_roles, make_client):
        resp = make_client(summary_roles.admin, api=True).get(reverse("summary:api:visual-list"))
        assert resp.status_code == 400


@pytest.mark.django_db
class TestVisualViewSetRetrieve:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_published(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.get(visual.get_api_detail())
        assert resp.status_code == 200
        assert resp.json()["id"] == visual.id
        assert resp.json()["visual_type"] == "PRISMA"
        assert resp.json()["url_update"] == visual.get_update_url()

    def test_unpublished(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA, published=False)
        for role in ("admin", "pm", "team", "reviewer"):
            client = make_client(getattr(summary_roles, role), api=True)
            assert client.get(visual.get_api_detail()).status_code == 200

        # non-members cannot see unpublished visuals in public assessments
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        for user in (None, summary_roles.other):
            assert make_client(user, api=True).get(visual.get_api_detail()).status_code == 404

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(visual.get_api_detail()).status_code == 403


@pytest.mark.django_db
class TestVisualViewSetEdit:
    @property
    def list_url(self):
        return reverse("summary:api:visual-list")

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_create(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.post(
            self.list_url, visual_payload(summary_data, slug=f"by-{role}"), format="json"
        )
        assert resp.status_code == 201, resp.content
        visual = models.Visual.objects.get(id=resp.json()["id"])
        assert visual.assessment == summary_data.assessment
        assert visual.slug == f"by-{role}"

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_create_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        n = models.Visual.objects.count()
        resp = client.post(self.list_url, visual_payload(summary_data), format="json")
        assert resp.status_code == 403
        assert models.Visual.objects.count() == n

    def test_create_other_assessment_denied(self, summary_data, summary_roles, make_client):
        # a team member of one assessment cannot create visuals in another
        other = baker.make("assessment.Assessment")
        client = make_client(summary_roles.team, api=True)
        resp = client.post(
            self.list_url, visual_payload(summary_data, assessment=other.id), format="json"
        )
        assert resp.status_code == 403

    def test_create_invalid_evidence_type(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.team, api=True)
        payload = visual_payload(summary_data, evidence_type=StudyType.ECO)
        resp = client.post(self.list_url, payload, format="json")
        assert resp.status_code == 400
        assert "evidence_type" in resp.json()

    def test_create_duplicate_slug(self, summary_data, summary_roles, make_visual, make_client):
        make_visual(VisualType.PRISMA, slug="new-visual")
        client = make_client(summary_roles.team, api=True)
        resp = client.post(self.list_url, visual_payload(summary_data), format="json")
        assert resp.status_code == 400

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_update(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        payload = visual_payload(summary_data, title=f"by {role}", slug=visual.slug)
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.patch(visual.get_api_detail(), payload, format="json")
        assert resp.status_code == 200, resp.content
        visual.refresh_from_db()
        assert visual.title == f"by {role}"

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_update_denied(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        payload = visual_payload(summary_data, title="nope", slug=visual.slug)
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.patch(visual.get_api_detail(), payload, format="json").status_code == 403
        visual.refresh_from_db()
        assert visual.title == "prisma"

    def test_put_not_allowed(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA)
        client = make_client(summary_roles.team, api=True)
        resp = client.put(visual.get_api_detail(), visual_payload(summary_data), format="json")
        assert resp.status_code == 405

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_delete(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        client = make_client(getattr(summary_roles, role), api=True)
        assert client.delete(visual.get_api_detail()).status_code == 204
        assert not models.Visual.objects.filter(id=visual.id).exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_delete_denied(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.delete(visual.get_api_detail()).status_code == 403
        assert models.Visual.objects.filter(id=visual.id).exists()


@pytest.mark.django_db
class TestVisualViewSetData:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_rob(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.ROB_HEATMAP)
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.get(visual.get_data_url() + JSON)
        assert resp.status_code == 200
        (row,) = resp.json()
        assert row["rob-score_id"] == summary_data.score.id

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.ROB_HEATMAP)
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(visual.get_data_url() + JSON).status_code == 403

    def test_unpublished(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.ROB_HEATMAP, published=False)
        url = visual.get_data_url() + JSON
        for role in ("team", "reviewer"):
            assert make_client(getattr(summary_roles, role), api=True).get(url).status_code == 200

        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        assert make_client(summary_roles.other, api=True).get(url).status_code == 404

    def test_data_pivot_file(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_FILE)
        resp = make_client(summary_roles.team, api=True).get(visual.get_data_url() + JSON)
        assert resp.status_code == 200
        assert resp.json() == [{"a": 1, "b": 2}, {"a": 3, "b": 4}]

    def test_data_pivot_query(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_QUERY)
        resp = make_client(summary_roles.team, api=True).get(visual.get_data_url() + JSON)
        assert resp.status_code == 200
        assert len(resp.json()) > 0

    @pytest.mark.parametrize("format", ["tsv", "xlsx"])
    def test_formats(self, summary_data, summary_roles, make_visual, format, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_FILE)
        resp = make_client(summary_roles.team, api=True).get(
            visual.get_data_url() + f"?format={format}"
        )
        assert resp.status_code == 200

    def test_unsupported(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA)
        resp = make_client(summary_roles.team, api=True).get(visual.get_data_url() + JSON)
        assert resp.status_code == 400
        assert resp.json() == {"error": "Data export not available for this visual type."}


@pytest.mark.django_db
class TestVisualViewSetJsonData:
    def url(self, visual):
        return reverse("summary:api:visual-json-data", args=(visual.id,))

    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_prisma(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.get(self.url(visual))
        assert resp.status_code == 200
        assert resp.json()["references"] == [summary_data.study.id, summary_data.reference.id]

    def test_other_types(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PLOTLY)
        resp = make_client(summary_roles.team, api=True).get(self.url(visual))
        assert resp.status_code == 200
        assert resp.json() == {}

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, summary_data, summary_roles, make_visual, role, make_client):
        visual = make_visual(VisualType.PRISMA)
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(self.url(visual)).status_code == 403


@pytest.mark.django_db
class TestSummaryTableViewSet:
    @property
    def list_url(self):
        return reverse("summary:api:summary-table-list")

    @pytest.fixture
    def unpublished(self, summary_data):
        return baker.make(
            "summary.SummaryTable",
            assessment=summary_data.assessment,
            title="Unpublished",
            slug="unpublished",
            content=summary_data.table.content,
            published=False,
        )

    def query(self, summary_data):
        return f"?assessment_id={summary_data.assessment.id}"

    def test_list_by_role(self, summary_data, summary_roles, unpublished, make_client):
        url = self.list_url + self.query(summary_data)
        for role in ("admin", "pm", "team", "reviewer"):
            resp = make_client(getattr(summary_roles, role), api=True).get(url)
            assert resp.status_code == 200
            ids = {t["id"] for t in resp.json()["results"]}
            assert ids == {summary_data.table.id, unpublished.id}

    def test_list_public(self, summary_data, summary_roles, unpublished, make_client):
        # non-members can only see published tables in public assessments
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        url = self.list_url + self.query(summary_data)
        for user in (None, summary_roles.other):
            resp = make_client(user, api=True).get(url)
            assert [t["id"] for t in resp.json()["results"]] == [summary_data.table.id]

    @pytest.mark.parametrize("role", [None, "other"])
    def test_list_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(self.list_url + self.query(summary_data)).status_code == 403

    def test_retrieve(self, summary_data, summary_roles, unpublished, make_client):
        table = summary_data.table
        resp = make_client(summary_roles.reviewer, api=True).get(table.get_api_url())
        assert resp.status_code == 200
        assert resp.json()["id"] == table.id
        assert resp.json()["url"] == table.get_absolute_url()

        for role in ("reviewer", "team"):
            client = make_client(getattr(summary_roles, role), api=True)
            assert client.get(unpublished.get_api_url()).status_code == 200

        # non-members cannot see unpublished tables in public assessments
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        client = make_client(summary_roles.other, api=True)
        assert client.get(table.get_api_url()).status_code == 200
        assert client.get(unpublished.get_api_url()).status_code == 404

    @pytest.mark.parametrize("role", [None, "other"])
    def test_retrieve_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(summary_data.table.get_api_url()).status_code == 403

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_create(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role), api=True)
        payload = table_payload(summary_data, title=f"by {role}", slug=f"by-{role}")
        resp = client.post(self.list_url, payload, format="json")
        assert resp.status_code == 201, resp.content
        assert models.SummaryTable.objects.get(id=resp.json()["id"]).title == f"by {role}"

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_create_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        n = models.SummaryTable.objects.count()
        resp = client.post(self.list_url, table_payload(summary_data), format="json")
        assert resp.status_code == 403
        assert models.SummaryTable.objects.count() == n

    def test_create_invalid_content(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.team, api=True)
        payload = table_payload(summary_data, content={"rows": "invalid"})
        resp = client.post(self.list_url, payload, format="json")
        assert resp.status_code == 400
        assert "content" in resp.json()

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_update(self, summary_data, summary_roles, role, make_client):
        table = summary_data.table
        client = make_client(getattr(summary_roles, role), api=True)
        payload = table_payload(summary_data, title="Table 1", slug="table-1", caption=f"by {role}")
        resp = client.patch(table.get_api_url(), payload, format="json")
        assert resp.status_code == 200, resp.content
        table.refresh_from_db()
        assert table.caption == f"by {role}"

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_update_denied(self, summary_data, summary_roles, role, make_client):
        table = summary_data.table
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        resp = client.patch(table.get_api_url(), {"caption": "nope"}, format="json")
        assert resp.status_code == 403
        table.refresh_from_db()
        assert table.caption == ""

    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_delete(self, summary_data, summary_roles, role, make_client):
        table = summary_data.table
        client = make_client(getattr(summary_roles, role), api=True)
        assert client.delete(table.get_api_url()).status_code == 204
        assert not models.SummaryTable.objects.filter(id=table.id).exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_delete_denied(self, summary_data, summary_roles, role, make_client):
        table = summary_data.table
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.delete(table.get_api_url()).status_code == 403
        assert models.SummaryTable.objects.filter(id=table.id).exists()

    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_docx(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.get(summary_data.table.get_api_word_url())
        assert resp.status_code == 200
        assert "wordprocessingml.document" in resp["Content-Type"]
        document = Document(BytesIO(resp.content))
        assert document.paragraphs[0].text == "Table 1"

    @pytest.mark.parametrize("role", [None, "other"])
    def test_docx_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(summary_data.table.get_api_word_url()).status_code == 403

    def test_docx_unpublished(self, summary_data, summary_roles, unpublished, make_client):
        url = unpublished.get_api_word_url()
        for role in ("team", "reviewer"):
            assert make_client(getattr(summary_roles, role), api=True).get(url).status_code == 200

        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        assert make_client(summary_roles.other, api=True).get(url).status_code == 404


@pytest.mark.django_db
class TestSummaryTableData:
    @property
    def url(self):
        return reverse("summary:api:summary-table-data")

    def query(self, summary_data, **kw):
        params = dict(
            assessment_id=summary_data.assessment.id,
            table_type=constants.TableType.STUDY_EVALUATION,
            data_source=DataSourceChoices.Study.value,
            published_only="true",
        )
        params.update(kw)
        return "&".join(f"{k}={v}" for k, v in params.items())

    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_study(self, materialized_views, summary_data, summary_roles, role, make_client):
        materialized_views()
        client = make_client(getattr(summary_roles, role), api=True)
        resp = client.get(self.url + "?" + self.query(summary_data))
        assert resp.status_code == 200, resp.content
        data = resp.json()
        assert [row["study_id"] for row in data["data"]] == [summary_data.study.id]
        assert [row["score_id"] for row in data["rob"]] == [summary_data.score.id]

    def test_animal(self, materialized_views, summary_data, summary_roles, make_client):
        materialized_views()
        client = make_client(summary_roles.team, api=True)
        query = self.query(summary_data, data_source=DataSourceChoices.Animal.value)
        resp = client.get(self.url + "?" + query)
        assert resp.status_code == 200, resp.content
        assert {row["type"] for row in resp.json()["data"]} == {
            "study",
            "experiment",
            "animal_group",
        }

    def test_unpublished(self, materialized_views, summary_data, summary_roles, make_client):
        materialized_views()
        baker.make(
            "study.Study", assessment=summary_data.assessment, bioassay=True, published=False
        )
        query = self.query(summary_data, published_only="false")

        # only reviewers or higher can request unpublished data
        resp = make_client(summary_roles.team, api=True).get(self.url + "?" + query)
        assert resp.status_code == 200
        assert len(resp.json()["data"]) == 2

        resp = make_client(summary_roles.reviewer, api=True).get(self.url + "?" + query)
        assert resp.status_code == 200
        assert len(resp.json()["data"]) == 2

        # non-members of public assessments can only request published data
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        client = make_client(summary_roles.other, api=True)
        resp = client.get(self.url + "?" + query)
        assert resp.status_code == 400
        assert "published_only" in resp.json()
        resp = client.get(self.url + "?" + self.query(summary_data, published_only="true"))
        assert resp.status_code == 200
        assert len(resp.json()["data"]) == 1

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, summary_data, summary_roles, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None, api=True)
        assert client.get(self.url + "?" + self.query(summary_data)).status_code == 403

    def test_invalid(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.team, api=True)
        resp = client.get(self.url + "?" + self.query(summary_data, data_source="nope"))
        assert resp.status_code == 400
        assert "data_source" in resp.json()

    def test_cached(self, materialized_views, summary_data, summary_roles, make_client):
        materialized_views()
        client = make_client(summary_roles.team, api=True)
        url = self.url + "?" + self.query(summary_data)
        assert len(client.get(url).json()["data"]) == 1

        baker.make("study.Study", assessment=summary_data.assessment, published=True)
        assert len(client.get(url).json()["data"]) == 1
