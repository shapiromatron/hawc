import pytest
from django.urls import reverse

from hawc.apps.summary import constants, models
from hawc.apps.summary.constants import VisualType

from .data import visual_post_data
from .test_views import table_post_data

# views which can be seen by all members of an assessment
VIEW_URLS = [
    "tables_list",
    "tables_detail",
    "visualization_list",
    "visualization_create_selector",  # a menu of options; creation is checked when creating
    "visualization_detail",
]

# views which can only be used by team members or higher
EDIT_URLS = [
    "tables_create_selector",
    "tables_create",
    "tables_copy",
    "tables_update",
    "tables_delete",
    "visualization_copy_selector",
    "visualization_create",
    "visualization_copy",
    "visualization_update",
    "visualization_update_settings",
    "visualization_delete",
]


@pytest.fixture
def urls(summary_data, make_visual):
    aid = summary_data.assessment.id
    visual = make_visual(VisualType.PRISMA)
    data_pivot = make_visual(VisualType.DATA_PIVOT_FILE)
    table = summary_data.table
    return {
        "tables_list": reverse("summary:tables_list", args=(aid,)),
        "tables_detail": table.get_absolute_url(),
        "tables_create_selector": reverse("summary:tables_create_selector", args=(aid,)),
        "tables_create": reverse("summary:tables_create", args=(aid, constants.TableType.GENERIC)),
        "tables_copy": reverse("summary:tables_copy", args=(aid,)),
        "tables_update": table.get_update_url(),
        "tables_delete": table.get_delete_url(),
        "visualization_list": reverse("summary:visualization_list", args=(aid,)),
        "visualization_create_selector": reverse(
            "summary:visualization_create_selector", args=(aid,)
        ),
        "visualization_create": reverse(
            "summary:visualization_create", args=(aid, VisualType.PRISMA)
        ),
        "visualization_copy_selector": reverse("summary:visualization_copy_selector", args=(aid,)),
        "visualization_copy": reverse("summary:visualization_copy", args=(aid, VisualType.PRISMA)),
        "visualization_detail": visual.get_absolute_url(),
        "visualization_update": visual.get_update_url(),
        "visualization_update_settings": data_pivot.get_dp_update_settings(),
        "visualization_delete": visual.get_delete_url(),
    }


@pytest.mark.django_db
class TestViewPermissions:
    @pytest.mark.parametrize("role", ["reviewer", "team", "pm", "admin"])
    @pytest.mark.parametrize("name", VIEW_URLS)
    def test_success(self, summary_data, summary_roles, urls, name, role, make_client):
        client = make_client(getattr(summary_roles, role))
        assert client.get(urls[name]).status_code == 200

    @pytest.mark.parametrize("role", [None, "other"])
    @pytest.mark.parametrize("name", VIEW_URLS)
    def test_failure(self, summary_data, summary_roles, urls, name, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        assert client.get(urls[name]).status_code == 403

    @pytest.mark.parametrize("name", VIEW_URLS)
    def test_public_assessment(self, summary_data, summary_roles, urls, name, make_client):
        # anyone can view public assessments
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        for user in (None, summary_roles.other):
            assert make_client(user).get(urls[name]).status_code == 200


@pytest.mark.django_db
class TestEditPermissions:
    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    @pytest.mark.parametrize("name", EDIT_URLS)
    def test_success(self, summary_data, summary_roles, urls, name, role, make_client):
        client = make_client(getattr(summary_roles, role))
        assert client.get(urls[name]).status_code == 200

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    @pytest.mark.parametrize("name", EDIT_URLS)
    def test_failure(self, summary_data, summary_roles, urls, name, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        assert client.get(urls[name]).status_code == 403

    @pytest.mark.parametrize("name", EDIT_URLS)
    def test_public_assessment(self, summary_data, summary_roles, urls, name, make_client):
        # public assessments can't be edited by everyone
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        for user in (None, summary_roles.other):
            assert make_client(user).get(urls[name]).status_code == 403


@pytest.mark.django_db
class TestCreatePermissions:
    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_table_success(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role))
        data = table_post_data(summary_data, title=f"by {role}", slug=f"by-{role}")
        resp = client.post(urls["tables_create"], data)
        assert resp.status_code == 302
        assert models.SummaryTable.objects.filter(slug=f"by-{role}").exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_table_failure(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        resp = client.post(urls["tables_create"], table_post_data(summary_data))
        assert resp.status_code == 403
        assert models.SummaryTable.objects.count() == 1

    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_visual_success(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role))
        data = visual_post_data(summary_data, VisualType.PRISMA, slug=f"by-{role}")
        resp = client.post(urls["visualization_create"], data)
        assert resp.status_code == 302
        assert models.Visual.objects.filter(slug=f"by-{role}").exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_visual_failure(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        data = visual_post_data(summary_data, VisualType.PRISMA)
        assert client.post(urls["visualization_create"], data).status_code == 403
        assert models.Visual.objects.count() == 2


@pytest.mark.django_db
class TestUpdatePermissions:
    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_table_success(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role))
        data = table_post_data(summary_data, title="Table 1", slug="table-1", caption=role)
        assert client.post(urls["tables_update"], data).status_code == 302
        summary_data.table.refresh_from_db()
        assert summary_data.table.caption == role

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_table_failure(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        data = table_post_data(summary_data, title="Table 1", slug="table-1", caption="nope")
        assert client.post(urls["tables_update"], data).status_code == 403
        summary_data.table.refresh_from_db()
        assert summary_data.table.caption == ""

    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_visual_success(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role))
        data = visual_post_data(summary_data, VisualType.PRISMA, title=role, slug="prisma")
        assert client.post(urls["visualization_update"], data).status_code == 302
        assert models.Visual.objects.get(slug="prisma").title == role

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_visual_failure(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        data = visual_post_data(summary_data, VisualType.PRISMA, title="nope", slug="prisma")
        assert client.post(urls["visualization_update"], data).status_code == 403
        assert models.Visual.objects.get(slug="prisma").title == "prisma"

    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_settings_success(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role))
        data = {"settings": f'{{"role": "{role}"}}'}
        assert client.post(urls["visualization_update_settings"], data).status_code == 302
        visual = models.Visual.objects.get(visual_type=VisualType.DATA_PIVOT_FILE)
        assert visual.settings == {"role": role}

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_settings_failure(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        data = {"settings": '{"role": "nope"}'}
        assert client.post(urls["visualization_update_settings"], data).status_code == 403
        visual = models.Visual.objects.get(visual_type=VisualType.DATA_PIVOT_FILE)
        assert visual.settings == {}


@pytest.mark.django_db
class TestDeletePermissions:
    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_success(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role))
        assert client.post(urls["tables_delete"]).status_code == 302
        assert client.post(urls["visualization_delete"]).status_code == 302
        assert not models.SummaryTable.objects.filter(id=summary_data.table.id).exists()
        assert not models.Visual.objects.filter(slug="prisma").exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, summary_data, summary_roles, urls, role, make_client):
        client = make_client(getattr(summary_roles, role) if role else None)
        assert client.post(urls["tables_delete"]).status_code == 403
        assert client.post(urls["visualization_delete"]).status_code == 403
        assert models.SummaryTable.objects.filter(id=summary_data.table.id).exists()
        assert models.Visual.objects.filter(slug="prisma").exists()


@pytest.mark.django_db
class TestUnpublished:
    """Only team members and higher can see unpublished items; reviewers see what's public."""

    @pytest.mark.parametrize("name", ["tables_detail", "visualization_detail"])
    @pytest.mark.parametrize("role", ["team", "pm", "admin"])
    def test_success(self, summary_data, summary_roles, urls, name, role, make_client):
        models.SummaryTable.objects.update(published=False)
        models.Visual.objects.update(published=False)
        assert make_client(getattr(summary_roles, role)).get(urls[name]).status_code == 200

    @pytest.mark.parametrize("name", ["tables_detail", "visualization_detail"])
    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, summary_data, summary_roles, urls, name, role, make_client):
        models.SummaryTable.objects.update(published=False)
        models.Visual.objects.update(published=False)
        client = make_client(getattr(summary_roles, role) if role else None)
        assert client.get(urls[name]).status_code == 403

    @pytest.mark.parametrize("name", ["tables_detail", "visualization_detail"])
    def test_public_assessment(self, summary_data, summary_roles, urls, name, make_client):
        summary_data.assessment.public_on = "2020-01-01T00:00:00Z"
        summary_data.assessment.save()
        models.SummaryTable.objects.update(published=False)
        models.Visual.objects.update(published=False)
        for user in (None, summary_roles.other, summary_roles.reviewer):
            assert make_client(user).get(urls[name]).status_code == 403
        assert make_client(summary_roles.team).get(urls[name]).status_code == 200

    @pytest.mark.parametrize("name", ["tables_list", "visualization_list"])
    def test_list(self, summary_data, summary_roles, urls, name, make_client):
        # unpublished items are not listed for reviewers
        models.SummaryTable.objects.update(published=False)
        models.Visual.objects.update(published=False)
        resp = make_client(summary_roles.reviewer).get(urls[name])
        assert list(resp.context["object_list"]) == []
        resp = make_client(summary_roles.team).get(urls[name])
        assert len(resp.context["object_list"]) >= 1
