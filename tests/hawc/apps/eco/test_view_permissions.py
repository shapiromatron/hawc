import pytest
from django.urls import reverse

from hawc.apps.eco import models

from .test_views import design_data


@pytest.mark.django_db
class TestCreatePermissions:
    def test_success(self, eco_data, eco_roles, make_client):
        url = reverse("eco:design_create", args=(eco_data.study.id,))
        for user in (eco_roles.admin, eco_roles.pm, eco_roles.team):
            client = make_client(user)
            assert client.get(url).status_code == 200
            n = models.Design.objects.count()
            resp = client.post(url, data=design_data(eco_data), follow=True)
            assert resp.status_code == 200
            assert models.Design.objects.count() == n + 1

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, eco_data, eco_roles, role, make_client):
        url = reverse("eco:design_create", args=(eco_data.study.id,))
        client = make_client(getattr(eco_roles, role) if role else None)
        n = models.Design.objects.count()
        assert client.get(url).status_code == 403
        assert client.post(url, data=design_data(eco_data)).status_code == 403
        assert models.Design.objects.count() == n


@pytest.mark.django_db
class TestDetailPermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, eco_data, eco_roles, role, make_client):
        client = make_client(getattr(eco_roles, role))
        assert client.get(eco_data.design.get_absolute_url()).status_code == 200

    @pytest.mark.parametrize("role", [None, "other"])
    def test_failure(self, eco_data, eco_roles, role, make_client):
        client = make_client(getattr(eco_roles, role) if role else None)
        assert client.get(eco_data.design.get_absolute_url()).status_code == 403


@pytest.mark.django_db
class TestUpdatePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, eco_data, eco_roles, role, make_client):
        client = make_client(getattr(eco_roles, role))
        url = eco_data.design.get_update_url()
        assert client.get(url).status_code == 200
        resp = client.post(url, data=design_data(eco_data, name=f"by {role}"), follow=True)
        assert resp.status_code == 200
        eco_data.design.refresh_from_db()
        assert eco_data.design.name == f"by {role}"

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, eco_data, eco_roles, role, make_client):
        client = make_client(getattr(eco_roles, role) if role else None)
        url = eco_data.design.get_update_url()
        assert client.get(url).status_code == 403
        assert client.post(url, data=design_data(eco_data, name="nope")).status_code == 403
        eco_data.design.refresh_from_db()
        assert eco_data.design.name == "Design 1"


@pytest.mark.django_db
class TestDeletePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, eco_data, eco_roles, role, make_client):
        client = make_client(getattr(eco_roles, role))
        assert client.get(eco_data.design.get_delete_url()).status_code == 200

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, eco_data, eco_roles, role, make_client):
        client = make_client(getattr(eco_roles, role) if role else None)
        url = eco_data.design.get_delete_url()
        assert client.get(url).status_code == 403
        assert client.post(url).status_code == 403
        assert models.Design.objects.filter(id=eco_data.design.id).exists()


@pytest.mark.django_db
class TestHtmxPermissions:
    @pytest.mark.parametrize("name", ["design", "cause", "effect", "result"])
    def test_read_permissions(self, eco_data, eco_roles, name, make_client):
        pk = getattr(eco_data, name).id
        url = reverse(
            f"eco:{name}-htmx" if name != "design" else "eco:design-htmx", args=(pk, "read")
        )
        assert make_client(eco_roles.reviewer, htmx=True).get(url).status_code == 200
        assert make_client(eco_roles.other, htmx=True).get(url).status_code == 403
        assert make_client(htmx=True).get(url).status_code == 403

    @pytest.mark.parametrize(
        ("name", "action", "method"),
        [
            ("design", "update", "get"),
            ("cause", "update", "get"),
            ("effect", "update", "get"),
            ("result", "update", "get"),
            ("cause", "delete", "post"),
            ("effect", "delete", "post"),
            ("result", "delete", "post"),
            ("cause", "clone", "post"),
            ("effect", "clone", "post"),
            ("result", "clone", "post"),
        ],
    )
    def test_edit_permissions(self, eco_data, eco_roles, name, action, method, make_client):
        pk = getattr(eco_data, name).id
        route = "eco:design-htmx" if name == "design" else f"eco:{name}-htmx"
        url = reverse(route, args=(pk, action))
        for user in (eco_roles.reviewer, eco_roles.other, None):
            client = make_client(user, htmx=True)
            assert getattr(client, method)(url).status_code == 403
        assert getattr(make_client(eco_roles.team, htmx=True), method)(url).status_code == 200

    @pytest.mark.parametrize("name", ["cause", "effect", "result"])
    def test_create_permissions(self, eco_data, eco_roles, name, make_client):
        url = reverse(f"eco:{name}-htmx", args=(eco_data.design.id, "create"))
        for user in (eco_roles.reviewer, eco_roles.other, None):
            assert make_client(user, htmx=True).get(url).status_code == 403
        assert make_client(eco_roles.team, htmx=True).get(url).status_code == 200
