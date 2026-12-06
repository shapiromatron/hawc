import pytest
from django.urls import reverse

from hawc.apps.bmd.models import Session


@pytest.mark.django_db
class TestCreatePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, bmd_data, bmd_roles, role, make_client):
        url = reverse("bmd:session_create", args=(bmd_data.continuous.id,))
        assert make_client(getattr(bmd_roles, role)).get(url).status_code == 302
        assert Session.objects.filter(endpoint=bmd_data.continuous).count() == 1

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, bmd_data, bmd_roles, role, make_client):
        url = reverse("bmd:session_create", args=(bmd_data.continuous.id,))
        client = make_client(getattr(bmd_roles, role) if role else None)
        assert client.get(url).status_code == 403
        assert not Session.objects.exists()


@pytest.mark.django_db
class TestReadPermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, bmd_data, bmd_roles, executed, role, make_client):
        client = make_client(getattr(bmd_roles, role))
        list_url = reverse("bmd:session_list", args=(bmd_data.continuous.id,))
        assert client.get(list_url).status_code == 200
        assert client.get(executed.get_absolute_url()).status_code == 200

    @pytest.mark.parametrize("role", [None, "other"])
    def test_failure(self, bmd_data, bmd_roles, executed, role, make_client):
        client = make_client(getattr(bmd_roles, role) if role else None)
        list_url = reverse("bmd:session_list", args=(bmd_data.continuous.id,))
        assert client.get(list_url).status_code == 403
        assert client.get(executed.get_absolute_url()).status_code == 403


@pytest.mark.django_db
class TestUpdatePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, bmd_roles, executed, role, make_client):
        client = make_client(getattr(bmd_roles, role))
        assert client.get(executed.get_update_url()).status_code == 200

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, bmd_roles, executed, role, make_client):
        client = make_client(getattr(bmd_roles, role) if role else None)
        assert client.get(executed.get_update_url()).status_code == 403


@pytest.mark.django_db
class TestDeletePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, bmd_roles, executed, role, make_client):
        client = make_client(getattr(bmd_roles, role))
        assert client.get(executed.get_delete_url()).status_code == 200
        assert client.post(executed.get_delete_url()).status_code == 302
        assert not Session.objects.filter(id=executed.id).exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, bmd_roles, executed, role, make_client):
        client = make_client(getattr(bmd_roles, role) if role else None)
        assert client.get(executed.get_delete_url()).status_code == 403
        assert client.post(executed.get_delete_url()).status_code == 403
        assert Session.objects.filter(id=executed.id).exists()
