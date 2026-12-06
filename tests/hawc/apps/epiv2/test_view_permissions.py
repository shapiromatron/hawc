import pytest
from django.urls import reverse

from hawc.apps.epiv2 import models

from .data import design_form_data


@pytest.mark.django_db
class TestCreatePermissions:
    def test_success(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design_create", args=(epiv2_data.study.id,))
        for user in (epiv2_roles.admin, epiv2_roles.pm, epiv2_roles.team):
            client = make_client(user)
            assert client.get(url).status_code == 200
            n = models.Design.objects.count()
            resp = client.post(url, data=design_form_data(epiv2_data), follow=True)
            assert resp.status_code == 200
            assert models.Design.objects.count() == n + 1

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:design_create", args=(epiv2_data.study.id,))
        client = make_client(getattr(epiv2_roles, role) if role else None)
        n = models.Design.objects.count()
        assert client.get(url).status_code == 403
        assert client.post(url, data=design_form_data(epiv2_data)).status_code == 403
        assert models.Design.objects.count() == n


@pytest.mark.django_db
class TestDetailPermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role))
        assert client.get(epiv2_data.design.get_absolute_url()).status_code == 200

    @pytest.mark.parametrize("role", [None, "other"])
    def test_failure(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role) if role else None)
        assert client.get(epiv2_data.design.get_absolute_url()).status_code == 403


@pytest.mark.django_db
class TestUpdatePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role))
        url = epiv2_data.design.get_update_url()
        assert client.get(url).status_code == 200
        resp = client.post(
            url, data=design_form_data(epiv2_data, summary=f"by {role}"), follow=True
        )
        assert resp.status_code == 200
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == f"by {role}"

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role) if role else None)
        url = epiv2_data.design.get_update_url()
        assert client.get(url).status_code == 403
        assert (
            client.post(url, data=design_form_data(epiv2_data, summary="nope")).status_code == 403
        )
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "Population 1"


@pytest.mark.django_db
class TestDeletePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role))
        url = epiv2_data.design.get_delete_url()
        assert client.get(url).status_code == 200
        assert client.post(url).status_code == 302
        assert not models.Design.objects.filter(id=epiv2_data.design.id).exists()

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_failure(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role) if role else None)
        url = epiv2_data.design.get_delete_url()
        assert client.get(url).status_code == 403
        assert client.post(url).status_code == 403
        assert models.Design.objects.filter(id=epiv2_data.design.id).exists()


@pytest.mark.django_db
class TestOutcomeListPermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:outcome", args=(epiv2_data.assessment.id,))
        assert make_client(getattr(epiv2_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize("role", [None, "other"])
    def test_failure(self, epiv2_data, epiv2_roles, role, make_client):
        url = reverse("epiv2:outcome", args=(epiv2_data.assessment.id,))
        client = make_client(getattr(epiv2_roles, role) if role else None)
        assert client.get(url).status_code == 403
