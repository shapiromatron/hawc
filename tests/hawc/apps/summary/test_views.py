import json

import pytest
from django.urls import reverse
from model_bakery import baker
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.summary import constants, models
from hawc.apps.summary.constants import StudyType, VisualType

from .data import build_dataset, visual_post_data

# visual types with a django template form
DJANGO_FORM_TYPES = {
    VisualType.BIOASSAY_AGGREGATION,
    VisualType.LITERATURE_TAGTREE,
    VisualType.EXTERNAL_SITE,
    VisualType.PLOTLY,
    VisualType.IMAGE,
    VisualType.DATA_PIVOT_QUERY,
    VisualType.DATA_PIVOT_FILE,
}


def create_url(summary_data, visual_type: VisualType) -> str:
    """URL to create a visual; types with multiple evidence types require specifying one."""
    args = [summary_data.assessment.id, visual_type]
    if len(constants.VISUAL_EVIDENCE_CHOICES[visual_type]) > 1:
        args.append(StudyType.BIOASSAY)
    return reverse("summary:visualization_create", args=args)


def table_post_data(summary_data, **kw) -> dict:
    data = dict(
        title="New table",
        slug="new-table",
        content=json.dumps(summary_data.table.content),
        published=True,
        caption="",
    )
    data.update(kw)
    return data


@pytest.mark.django_db
class TestSummaryTableList:
    def url(self, summary_data):
        return reverse("summary:tables_list", args=(summary_data.assessment.id,))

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

    def test_template(self, summary_data, summary_roles, make_client):
        resp = make_client(summary_roles.pm).get(self.url(summary_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/summarytable_list.html")

    def test_editors(self, summary_data, summary_roles, unpublished, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data))
        assert set(resp.context["object_list"]) == {summary_data.table, unpublished}
        assert "published" in resp.context["form"].fields

    def test_reviewers(self, summary_data, summary_roles, unpublished, make_client):
        resp = make_client(summary_roles.reviewer).get(self.url(summary_data))
        assert list(resp.context["object_list"]) == [summary_data.table]
        # reviewers have a limited set of filters
        assert "published" not in resp.context["form"].fields

    def test_filter(self, summary_data, summary_roles, unpublished, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data), {"title": "unpub"})
        assert list(resp.context["object_list"]) == [unpublished]


@pytest.mark.django_db
class TestSummaryTableDetail:
    def test_detail(self, summary_data, summary_roles, make_client):
        table = summary_data.table
        resp = make_client(summary_roles.reviewer).get(table.get_absolute_url())
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/summarytable_detail.html")
        assert resp.context["object"] == table
        assert resp.context["config"]["app"] == "summaryTableViewStartup"
        assert resp.context["config"]["data"] == {"table_id": table.id}
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert "Summary tables" in crumbs

    def test_unpublished(self, summary_data, summary_roles, make_client):
        summary_data.table.published = False
        summary_data.table.save()
        url = summary_data.table.get_absolute_url()
        assert make_client(summary_roles.team).get(url).status_code == 200
        assert make_client(summary_roles.reviewer).get(url).status_code == 403

    def test_unpublished_not_editable(self, summary_data, summary_roles, make_client):
        # team members can't see unpublished tables if the assessment can't be edited
        summary_data.assessment.editable = False
        summary_data.assessment.save()
        table = summary_data.table
        assert make_client(summary_roles.team).get(table.get_absolute_url()).status_code == 200
        table.published = False
        table.save()
        assert make_client(summary_roles.team).get(table.get_absolute_url()).status_code == 403

    def test_not_found(self, summary_data, summary_roles, make_client):
        url = reverse("summary:tables_detail", args=(summary_data.assessment.id, "missing"))
        assert make_client(summary_roles.pm).get(url).status_code == 404


@pytest.mark.django_db
class TestSummaryTableCreateSelector:
    def url(self, summary_data):
        return reverse("summary:tables_create_selector", args=(summary_data.assessment.id,))

    def test_get(self, summary_data, summary_roles, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/summarytable_selector.html")
        assert "Summary tables" in [c.name for c in resp.context["breadcrumbs"]]

    @pytest.mark.parametrize("table_type", list(constants.TableType))
    def test_redirect(self, summary_data, summary_roles, table_type, make_client):
        client = make_client(summary_roles.team)
        resp = client.post(self.url(summary_data), {"table_type": table_type})
        expected = reverse("summary:tables_create", args=(summary_data.assessment.id, table_type))
        assert resp.status_code == 302
        assert resp.url == expected
        assert client.get(expected).status_code == 200

    def test_invalid(self, summary_data, summary_roles, make_client):
        resp = make_client(summary_roles.team).post(self.url(summary_data), {"table_type": 99})
        assert resp.status_code == 200
        assert "table_type" in resp.context["form"].errors


@pytest.mark.django_db
class TestSummaryTableCreate:
    def url(self, summary_data, table_type=constants.TableType.GENERIC):
        return reverse("summary:tables_create", args=(summary_data.assessment.id, table_type))

    @pytest.mark.parametrize("table_type", list(constants.TableType))
    def test_get(self, summary_data, summary_roles, table_type, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data, table_type))
        assert resp.status_code == 200
        config = resp.context["config"]
        assert config["app"] == "summaryTableEditStartup"
        data = config["data"]
        assert data["assessment_id"] == summary_data.assessment.id
        assert data["is_create"] is True
        assert data["initial"]["table_type"] == table_type
        assert data["save_url"] == models.SummaryTable.get_api_list_url(summary_data.assessment.id)
        assert data["cancel_url"] == models.SummaryTable.get_list_url(summary_data.assessment.id)
        assert data["csrf"]

    def test_invalid_table_type(self, summary_data, summary_roles, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data, 99))
        assert resp.status_code == 404

    def test_post(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.team)
        resp = client.post(self.url(summary_data), table_post_data(summary_data))
        table = models.SummaryTable.objects.get(slug="new-table")
        assert resp.status_code == 302
        assert resp.url == table.get_absolute_url()
        assert table.assessment == summary_data.assessment
        assert table.table_type == constants.TableType.GENERIC

    def test_post_invalid(self, summary_data, summary_roles, make_client):
        data = table_post_data(summary_data, title="Table 1", slug="table-1")
        resp = make_client(summary_roles.team).post(self.url(summary_data), data)
        assert resp.status_code == 200
        assert {"title", "slug"} <= set(resp.context["form"].errors)
        assert models.SummaryTable.objects.count() == 1

    def test_initial(self, summary_data, summary_roles, make_client):
        # a table can be used as a template
        table = summary_data.table
        table.caption = "A caption"
        table.save()
        resp = make_client(summary_roles.team).get(self.url(summary_data), {"initial": table.id})
        assert resp.status_code == 200
        initial = resp.context["config"]["data"]["initial"]
        assert initial["title"] == "Table 1"
        assert initial["caption"] == "A caption"

    def test_initial_other_assessment(self, summary_data, summary_roles, make_client):
        # templates from assessments which cannot be viewed are ignored
        other = baker.make("summary.SummaryTable", title="Secret", slug="secret", content={})
        resp = make_client(summary_roles.team).get(self.url(summary_data), {"initial": other.id})
        assert resp.status_code == 200
        assert resp.context["config"]["data"]["initial"]["title"] == ""


@pytest.mark.django_db
class TestSummaryTableCopy:
    def url(self, summary_data):
        return reverse("summary:tables_copy", args=(summary_data.assessment.id,))

    def test_get(self, summary_data, summary_roles, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/copy_selector.html")
        assert [c.name for c in resp.context["breadcrumbs"]][-2:] == [
            "Summary tables",
            "Copy existing",
        ]
        assert list(resp.context["form"].fields["selector"].queryset) == [summary_data.table]

    def test_post(self, summary_data, summary_roles, make_client):
        resp = make_client(summary_roles.team).post(
            self.url(summary_data), {"selector": summary_data.table.id}
        )
        assert resp.status_code == 302
        create = reverse("summary:tables_create", args=(summary_data.assessment.id, 0))
        assert resp.url == f"{create}?initial={summary_data.table.id}"

    def test_post_invalid(self, summary_data, summary_roles, make_client):
        other = baker.make("summary.SummaryTable", title="Secret", slug="secret", content={})
        resp = make_client(summary_roles.team).post(self.url(summary_data), {"selector": other.id})
        assert resp.status_code == 200
        assert "selector" in resp.context["form"].errors


@pytest.mark.django_db
class TestSummaryTableUpdate:
    def test_get(self, summary_data, summary_roles, make_client):
        table = summary_data.table
        resp = make_client(summary_roles.team).get(table.get_update_url())
        assert resp.status_code == 200
        data = resp.context["config"]["data"]
        assert data["is_create"] is False
        assert data["initial"]["id"] == table.id
        assert data["save_url"] == table.get_api_url()
        assert data["cancel_url"] == table.get_absolute_url()
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-3:] == ["Summary tables", "Table 1", "Update"]

    def test_post(self, summary_data, summary_roles, make_client):
        table = summary_data.table
        data = table_post_data(summary_data, title="Table 1", slug="table-1", caption="Updated")
        resp = make_client(summary_roles.team).post(table.get_update_url(), data)
        assert resp.status_code == 302
        assert resp.url == table.get_absolute_url()
        table.refresh_from_db()
        assert table.caption == "Updated"

    def test_post_invalid(self, summary_data, summary_roles, make_client):
        table = summary_data.table
        data = table_post_data(summary_data, title="", content="not json")
        resp = make_client(summary_roles.team).post(table.get_update_url(), data)
        assert resp.status_code == 200
        assert {"title", "content"} <= set(resp.context["form"].errors)
        table.refresh_from_db()
        assert table.title == "Table 1"


@pytest.mark.django_db
class TestSummaryTableDelete:
    def test_get(self, summary_data, summary_roles, make_client):
        resp = make_client(summary_roles.team).get(summary_data.table.get_delete_url())
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/summarytable_confirm_delete.html")
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-3:] == ["Summary tables", "Table 1", "Delete"]

    def test_post(self, summary_data, summary_roles, make_client):
        table = summary_data.table
        resp = make_client(summary_roles.team).post(table.get_delete_url())
        assert resp.status_code == 302
        assert resp.url == models.SummaryTable.get_list_url(summary_data.assessment.id)
        assert not models.SummaryTable.objects.filter(id=table.id).exists()


@pytest.mark.django_db
class TestVisualizationList:
    def url(self, summary_data):
        return reverse("summary:visualization_list", args=(summary_data.assessment.id,))

    @pytest.fixture
    def visuals(self, summary_data, make_visual):
        return (
            make_visual(VisualType.PRISMA, title="Prisma diagram"),
            make_visual(VisualType.PLOTLY, title="Plotly chart", published=False),
        )

    def test_template(self, summary_data, summary_roles, visuals, make_client):
        resp = make_client(summary_roles.pm).get(self.url(summary_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/visual_list.html")

    def test_editors(self, summary_data, summary_roles, visuals, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data))
        assert set(resp.context["object_list"]) == set(visuals)
        assert "published" in resp.context["form"].fields

    def test_reviewers(self, summary_data, summary_roles, visuals, make_client):
        resp = make_client(summary_roles.reviewer).get(self.url(summary_data))
        assert list(resp.context["object_list"]) == [visuals[0]]
        assert "published" not in resp.context["form"].fields

    def test_filter(self, summary_data, summary_roles, visuals, make_client):
        resp = make_client(summary_roles.team).get(self.url(summary_data), {"title": "chart"})
        assert list(resp.context["object_list"]) == [visuals[1]]


@pytest.mark.django_db
class TestVisualizationSelectors:
    def test_create_selector(self, summary_data, summary_roles, make_client):
        url = reverse("summary:visualization_create_selector", args=(summary_data.assessment.id,))
        resp = make_client(summary_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/visual_selector.html")
        assert resp.context["action"] == "Create"
        assert resp.context["url_copy"] == "summary:visualization_create"
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-2:] == ["Visualizations", "Visualization selector"]

    def test_copy_selector(self, summary_data, summary_roles, make_client):
        url = reverse("summary:visualization_copy_selector", args=(summary_data.assessment.id,))
        resp = make_client(summary_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/visual_selector.html")
        assert resp.context["action"] == "Copy"
        assert resp.context["url_copy"] == "summary:visualization_copy"


@pytest.mark.django_db
class TestVisualizationCopy:
    def url(self, summary_data, visual_type=VisualType.PRISMA):
        return reverse("summary:visualization_copy", args=(summary_data.assessment.id, visual_type))

    def test_get(self, summary_data, summary_roles, make_visual, make_client):
        prisma = make_visual(VisualType.PRISMA)
        make_visual(VisualType.PLOTLY)
        resp = make_client(summary_roles.team).get(self.url(summary_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/copy_selector.html")
        # only visuals of the selected type
        assert list(resp.context["form"].fields["selector"].queryset) == [prisma]
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-2:] == ["Visualizations", "Copy existing"]

    def test_post(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA)
        resp = make_client(summary_roles.team).post(self.url(summary_data), {"selector": visual.id})
        create = reverse(
            "summary:visualization_create", args=(summary_data.assessment.id, VisualType.PRISMA)
        )
        assert resp.status_code == 302
        assert resp.url == f"{create}?initial={visual.id}"

    def test_post_data_pivot(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_FILE)
        data = {"selector": visual.id, "reset_row_overrides": "on"}
        url = self.url(summary_data, VisualType.DATA_PIVOT_FILE)
        resp = make_client(summary_roles.team).post(url, data)
        assert resp.status_code == 302
        assert resp.url.endswith(f"?initial={visual.id}&reset_row_overrides=1")

    def test_post_wrong_type(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PLOTLY)
        resp = make_client(summary_roles.team).post(self.url(summary_data), {"selector": visual.id})
        assert resp.status_code == 200
        assert "selector" in resp.context["form"].errors


@pytest.mark.django_db
class TestVisualizationRedirects:
    def test_by_id(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA)
        url = reverse("summary:visualization_detail_id", args=(visual.id,))
        resp = make_client().get(url)
        assert resp.status_code == 302
        assert resp.url == visual.get_absolute_url()

    def test_by_id_not_found(self, make_client):
        url = reverse("summary:visualization_detail_id", args=(999999,))
        assert make_client().get(url).status_code == 404

    def test_legacy_data_pivot(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_FILE, dp_slug="legacy-slug")
        url = reverse(
            "summary:legacy-dp-redirect", args=(summary_data.assessment.id, "legacy-slug")
        )
        resp = make_client().get(url)
        assert resp.status_code == 302
        assert resp.url == visual.get_absolute_url()

    def test_legacy_data_pivot_not_found(self, summary_data, make_client):
        url = reverse("summary:legacy-dp-redirect", args=(summary_data.assessment.id, "missing"))
        assert make_client().get(url).status_code == 404


@pytest.mark.django_db
class TestVisualizationDetail:
    @pytest.mark.parametrize(
        ("visual_type", "template"),
        [
            (VisualType.BIOASSAY_AGGREGATION, "summary/visual_detail.html"),
            (VisualType.BIOASSAY_CROSSVIEW, "summary/visual_detail.html"),
            (VisualType.ROB_HEATMAP, "summary/visual_detail.html"),
            (VisualType.LITERATURE_TAGTREE, "summary/visual_detail.html"),
            (VisualType.EXTERNAL_SITE, "summary/visual_detail.html"),
            (VisualType.EXPLORE_HEATMAP, "summary/visual_detail.html"),
            (VisualType.DATA_PIVOT_QUERY, "summary/visual_detail_dp.html"),
            (VisualType.DATA_PIVOT_FILE, "summary/visual_detail_dp.html"),
            (VisualType.PLOTLY, "summary/visual_detail_plotly.html"),
            (VisualType.IMAGE, "summary/visual_detail_image.html"),
            (VisualType.PRISMA, "summary/visual_detail_prisma.html"),
        ],
    )
    def test_templates(
        self, summary_data, summary_roles, make_visual, visual_type, template, make_client
    ):
        visual = make_visual(visual_type)
        if visual_type == VisualType.IMAGE:
            visual.image = "summary/visual/images/example.png"
            visual.save()
        resp = make_client(summary_roles.reviewer).get(visual.get_absolute_url())
        assert resp.status_code == 200
        assertTemplateUsed(resp, template)
        assert resp.context["object"] == visual
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-2:] == ["Visualizations", visual.title]

    def test_config(self, summary_data, summary_roles, make_visual, make_client):
        prisma = make_visual(VisualType.PRISMA)
        resp = make_client(summary_roles.reviewer).get(prisma.get_absolute_url())
        config = resp.context["config"]
        assert config["settings"] == prisma.settings
        assert config["api_data_url"] == prisma.read_config()["api_data_url"]
        assert config["csrf"]

        resp = make_client(summary_roles.reviewer).get(
            make_visual(VisualType.PLOTLY).get_absolute_url()
        )
        assert set(resp.context["config"]) == {"csrf"}

    def test_unpublished(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA, published=False)
        assert make_client(summary_roles.team).get(visual.get_absolute_url()).status_code == 200
        assert make_client(summary_roles.reviewer).get(visual.get_absolute_url()).status_code == 403

    def test_not_found(self, summary_data, summary_roles, make_client):
        url = reverse("summary:visualization_detail", args=(summary_data.assessment.id, "missing"))
        assert make_client(summary_roles.pm).get(url).status_code == 404


@pytest.mark.django_db
class TestVisualizationCreate:
    @pytest.mark.parametrize("visual_type", list(VisualType))
    def test_get(self, summary_data, summary_roles, visual_type, make_client):
        resp = make_client(summary_roles.team).get(create_url(summary_data, visual_type))
        assert resp.status_code == 200
        if visual_type in DJANGO_FORM_TYPES:
            assertTemplateUsed(resp, "summary/visual_form_django.html")
        else:
            assertTemplateUsed(resp, "summary/visual_form.html")
        config = resp.context["config"]
        assert config["assessment"] == summary_data.assessment.id
        assert config["crud"] == "Create"
        assert config["isCreate"] is True
        assert config["visual_type"] == visual_type
        assert config["data_url"] == reverse("summary:api:visual-list")
        assert config["cancel_url"] == reverse(
            "summary:visualization_list", args=(summary_data.assessment.id,)
        )
        assert resp.context["smart_tag_form"]
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-2:] == ["Visualizations", "Create visual"]

    @pytest.mark.parametrize("visual_type", list(VisualType))
    def test_post(self, summary_data, summary_roles, visual_type, make_client):
        url = create_url(summary_data, visual_type)
        data = visual_post_data(summary_data, visual_type)
        resp = make_client(summary_roles.team).post(url, data)
        assert resp.status_code == 302, (
            getattr(resp, "context", None) and resp.context["form"].errors
        )
        visual = models.Visual.objects.get(slug=data["slug"])
        assert visual.assessment == summary_data.assessment
        assert visual.visual_type == visual_type
        if visual.is_data_pivot:
            # data pivots are customized after they're created
            assert resp.url == visual.get_dp_update_settings()
        else:
            assert resp.url == visual.get_absolute_url()

    def test_post_invalid(self, summary_data, summary_roles, make_visual, make_client):
        make_visual(VisualType.PRISMA, title="Existing", slug="existing")
        url = create_url(summary_data, VisualType.PRISMA)
        data = visual_post_data(summary_data, VisualType.PRISMA, title="Existing", slug="existing")
        resp = make_client(summary_roles.team).post(url, data)
        assert resp.status_code == 200
        assert {"title", "slug"} <= set(resp.context["form"].errors)
        assert models.Visual.objects.count() == 1

    def test_invalid_visual_type(self, summary_data, summary_roles, make_client):
        url = reverse("summary:visualization_create", args=(summary_data.assessment.id, 999))
        assert make_client(summary_roles.team).get(url).status_code == 404

    def test_evidence_type_required(self, summary_data, summary_roles, make_client):
        url = reverse(
            "summary:visualization_create",
            args=(summary_data.assessment.id, VisualType.DATA_PIVOT_QUERY),
        )
        assert make_client(summary_roles.team).get(url).status_code == 400

    @pytest.mark.parametrize(
        ("visual_type", "study_type"),
        [
            (VisualType.DATA_PIVOT_QUERY, 99),
            (VisualType.DATA_PIVOT_QUERY, StudyType.OTHER),
            (VisualType.PRISMA, StudyType.BIOASSAY),
        ],
    )
    def test_invalid_evidence_type(
        self, summary_data, summary_roles, visual_type, study_type, make_client
    ):
        url = reverse(
            "summary:visualization_create",
            args=(summary_data.assessment.id, visual_type, study_type),
        )
        assert make_client(summary_roles.team).get(url).status_code == 404

    @pytest.mark.parametrize("study_type", [StudyType.BIOASSAY, StudyType.EPI, StudyType.ECO])
    def test_data_pivot_evidence_types(self, summary_data, summary_roles, study_type, make_client):
        url = reverse(
            "summary:visualization_create",
            args=(summary_data.assessment.id, VisualType.DATA_PIVOT_QUERY, study_type),
        )
        resp = make_client(summary_roles.team).get(url)
        assert resp.status_code == 200
        assert resp.context["config"]["evidence_type"] == study_type

    def test_initial(self, summary_data, summary_roles, make_visual, make_client):
        # an existing visual can be used as a template
        visual = make_visual(VisualType.DATA_PIVOT_QUERY, evidence_type=StudyType.BIOASSAY)
        url = reverse(
            "summary:visualization_create",
            args=(summary_data.assessment.id, VisualType.DATA_PIVOT_QUERY),
        )
        resp = make_client(summary_roles.team).get(url, {"initial": visual.id})
        assert resp.status_code == 200
        assert resp.context["form"].initial["title"] == visual.title
        assert resp.context["config"]["evidence_type"] == StudyType.BIOASSAY

    def test_wip_visual_denied(
        self, summary_data, summary_roles, monkeypatch, settings, make_client
    ):
        monkeypatch.setattr(constants, "WIP_VISUALS", [VisualType.PRISMA])
        monkeypatch.setattr(settings.HAWC_FEATURES, "ENABLE_WIP_VISUALS", False)
        resp = make_client(summary_roles.team).get(create_url(summary_data, VisualType.PRISMA))
        assert resp.status_code == 403
        # visuals which are not work in progress are not affected
        resp = make_client(summary_roles.team).get(create_url(summary_data, VisualType.PLOTLY))
        assert resp.status_code == 200

    def test_wip_visual_enabled(
        self, summary_data, summary_roles, monkeypatch, settings, make_client
    ):
        monkeypatch.setattr(constants, "WIP_VISUALS", [VisualType.PRISMA])
        monkeypatch.setattr(settings.HAWC_FEATURES, "ENABLE_WIP_VISUALS", True)
        resp = make_client(summary_roles.team).get(create_url(summary_data, VisualType.PRISMA))
        assert resp.status_code == 200


@pytest.mark.django_db
class TestVisualizationUpdate:
    @pytest.mark.parametrize("visual_type", list(VisualType))
    def test_get(self, summary_data, summary_roles, make_visual, visual_type, make_client):
        visual = make_visual(visual_type)
        resp = make_client(summary_roles.team).get(visual.get_update_url())
        assert resp.status_code == 200
        if visual_type in DJANGO_FORM_TYPES:
            assertTemplateUsed(resp, "summary/visual_form_django.html")
        else:
            assertTemplateUsed(resp, "summary/visual_form.html")
        config = resp.context["config"]
        assert config["crud"] == "Update"
        assert config["isCreate"] is False
        assert config["evidence_type"] == visual.evidence_type
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-3:] == ["Visualizations", visual.title, "Update"]

    def test_post(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PLOTLY)
        data = visual_post_data(
            summary_data, VisualType.PLOTLY, title="Updated", slug=visual.slug, caption="Caption"
        )
        resp = make_client(summary_roles.team).post(visual.get_update_url(), data)
        assert resp.status_code == 302
        assert resp.url == visual.get_absolute_url()
        visual.refresh_from_db()
        assert visual.title == "Updated"
        assert visual.caption == "Caption"

    def test_post_data_pivot(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_FILE)
        data = visual_post_data(summary_data, VisualType.DATA_PIVOT_FILE, slug=visual.slug)
        resp = make_client(summary_roles.team).post(visual.get_update_url(), data)
        assert resp.status_code == 302
        assert resp.url == visual.get_dp_update_settings()

    def test_post_invalid(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PLOTLY)
        data = visual_post_data(summary_data, VisualType.PLOTLY, title="", settings="{}")
        resp = make_client(summary_roles.team).post(visual.get_update_url(), data)
        assert resp.status_code == 200
        assert {"title", "settings"} <= set(resp.context["form"].errors)
        visual.refresh_from_db()
        assert visual.title == "plotly"


@pytest.mark.django_db
class TestVisualizationUpdateSettings:
    @pytest.mark.parametrize(
        "visual_type", [VisualType.DATA_PIVOT_QUERY, VisualType.DATA_PIVOT_FILE]
    )
    def test_get(self, summary_data, summary_roles, make_visual, visual_type, make_client):
        visual = make_visual(visual_type, settings={"a": 1})
        resp = make_client(summary_roles.team).get(visual.get_dp_update_settings())
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/visual_update_settings.html")
        assert resp.context["config"] == {
            "data_url": visual.get_data_url() + "?format=tsv",
            "settings": {"a": 1},
        }
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-3:] == ["Visualizations", visual.title, "Update"]

    def test_not_data_pivot(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA)
        assert (
            make_client(summary_roles.team).get(visual.get_dp_update_settings()).status_code == 404
        )

    def test_post(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_FILE)
        resp = make_client(summary_roles.team).post(
            visual.get_dp_update_settings(), {"settings": '{"b": 2}'}
        )
        assert resp.status_code == 302
        assert resp.url == visual.get_absolute_url()
        visual.refresh_from_db()
        assert visual.settings == {"b": 2}

    def test_post_invalid(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.DATA_PIVOT_FILE, settings={"a": 1})
        resp = make_client(summary_roles.team).post(
            visual.get_dp_update_settings(), {"settings": "nope"}
        )
        assert resp.status_code == 200
        assert "settings" in resp.context["form"].errors
        visual.refresh_from_db()
        assert visual.settings == {"a": 1}


@pytest.mark.django_db
class TestVisualizationDelete:
    def test_get(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA)
        resp = make_client(summary_roles.team).get(visual.get_delete_url())
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/visual_confirm_delete.html")
        crumbs = [c.name for c in resp.context["breadcrumbs"]]
        assert crumbs[-3:] == ["Visualizations", visual.title, "Delete"]

    def test_post(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(VisualType.PRISMA)
        resp = make_client(summary_roles.team).post(visual.get_delete_url())
        assert resp.status_code == 302
        assert resp.url == models.Visual.get_list_url(summary_data.assessment.id)
        assert not models.Visual.objects.filter(id=visual.id).exists()

    def test_data_pivot_dataset_retained(
        self, summary_data, summary_roles, make_visual, make_client
    ):
        # deleting a visual doesn't delete the dataset it uses
        dataset = build_dataset(summary_data.assessment)
        visual = make_visual(VisualType.DATA_PIVOT_FILE, dataset=dataset)
        make_client(summary_roles.team).post(visual.get_delete_url())
        assert not models.Visual.objects.filter(id=visual.id).exists()
        dataset.refresh_from_db()


@pytest.mark.django_db
class TestDatasetInteractivity:
    def test_get(self, make_client):
        resp = make_client().get(reverse("summary:dataset_interactivity"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "summary/dataset_interactivity.html")
