import io

import pandas as pd
import pytest
from django.urls import reverse
from django.utils.html import urlencode
from model_bakery import baker
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.hawc_admin import views

ACTIONS = [
    "assessment_size",
    "assessment_growth",
    "assessment_profile",
    "growth",
    "users",
    "daily_changes",
]


def dashboard(action: str = "", **params) -> str:
    url = reverse("admin_dashboard")
    query = urlencode({"action": action, **params}) if action else ""
    return f"{url}?{query}" if query else url


@pytest.mark.django_db
class TestSwagger:
    def test_get(self, roles, make_client):
        resp = make_client(roles.admin).get(reverse("swagger"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/swagger.html")


@pytest.mark.django_db
class TestDashboard:
    def test_index(self, roles, make_client):
        resp = make_client(roles.admin).get(dashboard())
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/dashboard.html")

    def test_htmx_get(self):
        pm_client = get_client("pm")
        admin_client = get_client("admin")
        actions = [
            "assessment_size",
            "assessment_growth",
            "assessment_profile",
            "growth",
            "users",
            "daily_changes",
        ]
        for action in actions:
            url = reverse("admin_dashboard") + f"?action={action}"
            resp = pm_client.get(url)
            check_admin_login_redirect(resp)
            resp = admin_client.get(url)
            assert resp.status_code == 200

    def test_actions_are_methods(self):
        assert views.Dashboard.actions == set(ACTIONS)
        for action in views.Dashboard.actions:
            assert callable(getattr(views.Dashboard, action))

    def test_assessment_size(self, admin_data, roles, make_client):
        resp = make_client(roles.admin, htmx=True).get(dashboard("assessment_size"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/fragments/assessment_size.html")
        table = resp.context["table"]
        assert f"<a href='/assessment/{admin_data.assessment.id}/'>" in table
        assert 'id="table"' in table
        assert "num ani endpoints" in table

    def test_assessment_growth(self, admin_data, roles, make_client):
        resp = make_client(roles.admin, htmx=True).get(dashboard("assessment_growth"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/fragments/assessment_growth.html")
        assert str(admin_data.assessment.id) in resp.context["matrix"]
        assert "assessment_id" in resp.context["form"].fields

    def test_assessment_growth_no_data(self, db, roles, make_client):
        # without data the matrix cannot be built
        resp = make_client(roles.admin, htmx=True).get(dashboard("assessment_growth"))
        assert resp.status_code == 200
        assert resp.context["matrix"] is None

    def test_assessment_profile(self, admin_data, roles, make_client):
        client = make_client(roles.admin, htmx=True)
        url = dashboard("assessment_profile")

        # unbound
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/fragments/assessment_profile.html")
        assert resp.context["assessment"] is None
        assert resp.context["fig"] is None

        # bound
        resp = client.get(
            dashboard("assessment_profile", assessment_id=admin_data.assessment.id, grouper="ME")
        )
        assert resp.status_code == 200
        assert resp.context["assessment"] == admin_data.assessment
        assert resp.context["fig"] is not None

    def test_assessment_profile_invalid(self, admin_data, roles, make_client):
        client = make_client(roles.admin, htmx=True)
        resp = client.get(dashboard("assessment_profile", assessment_id="nope"))
        assert resp.status_code == 200
        assert resp.context["fig"] is None
        assert "assessment_id" in resp.context["form"].errors

    def test_assessment_profile_no_data(self, db, roles, make_client):
        item = baker.make("assessment.Assessment")
        client = make_client(roles.admin, htmx=True)
        url = dashboard("assessment_profile", assessment_id=item.id)
        assert client.get(url).status_code == 404

    def test_growth(self, admin_data, roles, make_client):
        client = make_client(roles.admin, htmx=True)
        url = dashboard("growth")

        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/fragments/growth.html")
        assert resp.context["fig"] is not None  # the form's defaults are valid

        resp = client.get(dashboard("growth", model="visual", grouper="year", cumulative="on"))
        assert resp.status_code == 200
        assert resp.context["df"] is not None
        assert resp.context["fig"].layout.title.text == "Cumulative # of visuals"

    def test_growth_invalid(self, admin_data, roles, make_client):
        resp = make_client(roles.admin, htmx=True).get(dashboard("growth", model="nope"))
        assert resp.status_code == 200
        assert resp.context["fig"] is None
        assert resp.context["df"] is None
        assert "model" in resp.context["form"].errors

    def test_users(self, admin_data, roles, make_client):
        resp = make_client(roles.admin, htmx=True).get(dashboard("users"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/fragments/users.html")
        assert set(resp.context.flatten()) >= {"growth", "active", "logins"}

    def test_daily_changes(self, roles, make_revisions, make_client):
        make_revisions(30)
        resp = make_client(roles.admin, htmx=True).get(dashboard("daily_changes"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/fragments/changes.html")
        assert {"lines", "boxplot", "punchcard"} <= set(resp.context.flatten())


@pytest.mark.django_db
class TestMediaPreview:
    @property
    def url(self):
        return reverse("admin_media_preview")

    def get(self, roles, make_client, item=None):
        params = {} if item is None else {"item": item}
        resp = make_client(roles.admin).get(self.url, params)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "admin/media_preview.html")
        return resp

    def test_no_item(self, media_root, roles, make_client):
        context = self.get(roles, make_client).context
        assert context["has_object"] is False
        assert context["object_name"] == "."

    def test_missing_item(self, media_root, roles, make_client):
        context = self.get(roles, make_client, "missing.txt").context
        assert context["has_object"] is False
        assert context["object_name"] == "missing.txt"

    @pytest.mark.parametrize("name", ["data.csv", "data.json", "data.ris", "notes.TXT"])
    def test_text(self, media_root, roles, name, make_client):
        (media_root / name).write_text("a,b\n1,2\n")
        context = self.get(roles, make_client, name).context
        assert context["has_object"] is True
        assert context["object_text"] == "a,b\n1,2\n"
        assert context["object_uri"] == f"http://testserver/media/{name}"
        assert context["suffix"] == (media_root / name).suffix.lower()
        assert "object_html" not in context

    def test_excel(self, media_root, roles, make_client):
        buffer = io.BytesIO()
        pd.DataFrame({"colA": [1], "colB": ["two"]}).to_excel(buffer, index=False)
        (media_root / "data.xlsx").write_bytes(buffer.getvalue())
        context = self.get(roles, make_client, "data.xlsx").context
        assert context["has_object"] is True
        assert "<th>colA</th>" in context["object_html"]
        assert "<td>two</td>" in context["object_html"]
        assert "object_text" not in context

    @pytest.mark.parametrize("name", ["a.jpg", "a.jpeg", "a.png", "a.tif", "a.tiff", "a.PNG"])
    def test_image(self, media_root, roles, name, make_client):
        (media_root / name).write_bytes(b"not really an image")
        context = self.get(roles, make_client, name).context
        assert context["object_image"] is True
        assert "object_text" not in context

    def test_pdf(self, media_root, roles, make_client):
        (media_root / "report.pdf").write_bytes(b"%PDF")
        context = self.get(roles, make_client, "report.pdf").context
        assert context["object_pdf"] is True
        assert "object_image" not in context

    def test_other_suffix(self, media_root, roles, make_client):
        (media_root / "archive.zip").write_bytes(b"zip")
        context = self.get(roles, make_client, "archive.zip").context
        assert context["has_object"] is True
        assert context["suffix"] == ".zip"
        for key in ("object_text", "object_html", "object_image", "object_pdf"):
            assert key not in context

    def test_nested(self, media_root, roles, make_client):
        (media_root / "assessment").mkdir()
        (media_root / "assessment" / "notes.txt").write_text("nested")
        context = self.get(roles, make_client, "assessment/notes.txt").context
        assert context["object_text"] == "nested"
        assert context["object_uri"] == "http://testserver/media/assessment/notes.txt"

    def test_outside_media_root(self, media_root, roles, make_client, tmp_path):
        # files outside of the media root cannot be read
        (tmp_path / "secret.txt").write_text("secret")
        context = self.get(roles, make_client, "../secret.txt").context
        assert context["has_object"] is False
        assert "object_text" not in context

    def test_absolute_path(self, media_root, roles, make_client, tmp_path):
        secret = tmp_path / "secret.txt"
        secret.write_text("secret")
        context = self.get(roles, make_client, str(secret)).context
        assert context["has_object"] is False
        assert "object_text" not in context

    def test_media_root_itself(self, media_root, roles, make_client):
        context = self.get(roles, make_client, ".").context
        assert context["has_object"] is False
