import json

import pytest
from django.urls import reverse

from .data import SCHEMA

EDITORS = ("admin", "pm", "team")
READ_ONLY = (None, "other", "reviewer")
NO_ACCESS = (None, "other")


def _user(roles, role):
    return getattr(roles, role) if role else None


@pytest.mark.django_db
class TestBindingListPermissions:
    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, udf_data, udf_roles, role, make_client):
        url = reverse("udf:binding-list", args=(udf_data.assessment.id,))
        assert make_client(_user(udf_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize(("role", "status"), [(None, 403), ("other", 403), ("reviewer", 403)])
    def test_failure(self, udf_data, udf_roles, role, status, make_client):
        url = reverse("udf:binding-list", args=(udf_data.assessment.id,))
        assert make_client(_user(udf_roles, role)).get(url).status_code == status


@pytest.mark.django_db
class TestBindingReadPermissions:
    @pytest.fixture(params=["model", "tag"])
    def url(self, request, udf_data):
        binding = getattr(udf_data, f"{request.param}_binding")
        return reverse("udf:binding_htmx", args=(request.param, binding.id, "read"))

    @pytest.mark.parametrize("role", [*EDITORS, "reviewer"])
    def test_success(self, udf_roles, role, url, make_client):
        assert make_client(_user(udf_roles, role), htmx=True).get(url).status_code == 200

    @pytest.mark.parametrize("role", NO_ACCESS)
    def test_failure(self, udf_roles, role, url, make_client):
        assert make_client(_user(udf_roles, role), htmx=True).get(url).status_code == 403


@pytest.mark.django_db
class TestBindingEditPermissions:
    @pytest.fixture(params=["model", "tag"])
    def binding_type(self, request):
        return request.param

    @pytest.fixture(params=["update", "delete"])
    def url(self, request, udf_data, binding_type):
        binding = getattr(udf_data, f"{binding_type}_binding")
        return reverse("udf:binding_htmx", args=(binding_type, binding.id, request.param))

    @pytest.mark.parametrize("role", EDITORS)
    def test_get_success(self, udf_roles, role, url, make_client):
        assert make_client(_user(udf_roles, role), htmx=True).get(url).status_code == 200

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_get_failure(self, udf_roles, role, url, make_client):
        assert make_client(_user(udf_roles, role), htmx=True).get(url).status_code == 403

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_delete_failure(self, udf_data, udf_roles, role, binding_type, make_client):
        binding = getattr(udf_data, f"{binding_type}_binding")
        url = reverse("udf:binding_htmx", args=(binding_type, binding.id, "delete"))
        assert make_client(_user(udf_roles, role), htmx=True).post(url).status_code == 403
        type(binding).objects.get(id=binding.id)

    @pytest.mark.parametrize("role", EDITORS)
    def test_create_get_success(self, udf_data, udf_roles, role, binding_type, make_client):
        url = reverse("udf:binding_create", args=(udf_data.assessment.id, binding_type))
        assert make_client(_user(udf_roles, role), htmx=True).get(url).status_code == 200

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_create_failure(self, udf_data, udf_roles, role, binding_type, make_client):
        url = reverse("udf:binding_create", args=(udf_data.assessment.id, binding_type))
        assert make_client(_user(udf_roles, role), htmx=True).get(url).status_code == 403


@pytest.mark.django_db
class TestFormPermissions:
    """Forms are owned by a user, not an assessment; roles are creator, editor, or staff."""

    @pytest.mark.parametrize("name", ["udf_list", "udf_create"])
    def test_login_required(self, udf_data, name, make_client):
        resp = make_client().get(reverse(f"udf:{name}"))
        assert resp.status_code == 302
        assert resp.url.startswith(reverse("user:login"))

    @pytest.mark.parametrize("role", ["creator", "editor", "admin"])
    def test_update_allowed(self, udf_data, udf_roles, role, make_client):
        url = reverse("udf:udf_update", args=(udf_data.form.id,))
        assert make_client(_user(udf_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize("role", ["pm", "team", "reviewer", "other"])
    def test_update_denied(self, udf_data, udf_roles, role, make_client):
        url = reverse("udf:udf_update", args=(udf_data.form.id,))
        data = {"name": "x", "description": "x", "schema": json.dumps(SCHEMA)}
        client = make_client(_user(udf_roles, role))
        assert client.get(url).status_code == 403
        assert client.post(url, data=data).status_code == 403
        udf_data.form.refresh_from_db()
        assert udf_data.form.name == "demo form"
