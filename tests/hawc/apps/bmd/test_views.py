import pytest
from django.urls import reverse

from hawc.apps.bmd import models


@pytest.mark.django_db
class TestSessionCreate:
    def test_success(self, bmd_data, bmd_roles, make_client):
        url = reverse("bmd:session_create", args=(bmd_data.dichotomous.id,))
        n = models.Session.objects.count()
        resp = make_client(bmd_roles.team).get(url)
        assert resp.status_code == 302
        assert models.Session.objects.count() == n + 1
        assert resp.url == models.Session.objects.latest("id").get_update_url()

    def test_bad_data_type(self, bmd_data, bmd_roles, make_client):
        url = reverse("bmd:session_create", args=(bmd_data.percent_diff.id,))
        assert make_client(bmd_roles.team).get(url).status_code == 400

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_forbidden(self, bmd_data, bmd_roles, make_client, role):
        url = reverse("bmd:session_create", args=(bmd_data.dichotomous.id,))
        client = make_client(getattr(bmd_roles, role) if role else None)
        assert client.get(url).status_code == 403

    def test_missing_endpoint(self, bmd_roles, make_client):
        url = reverse("bmd:session_create", args=(999999,))
        assert make_client(bmd_roles.admin).get(url).status_code == 404


@pytest.mark.django_db
class TestSessionViews:
    def test_list(self, bmd_data, bmd_sessions, bmd_roles, make_client):
        url = reverse("bmd:session_list", args=(bmd_data.dichotomous.id,))
        resp = make_client(bmd_roles.reviewer).get(url)
        assert resp.status_code == 200
        assert set(resp.context["object_list"]) == {bmd_sessions.dichotomous, bmd_sessions.legacy}

    @pytest.mark.parametrize(
        ("which", "app"), [("dichotomous", "bmds3Startup"), ("legacy", "bmds2Startup")]
    )
    def test_detail(self, bmd_sessions, bmd_roles, make_client, which, app):
        session = getattr(bmd_sessions, which)
        resp = make_client(bmd_roles.reviewer).get(session.get_absolute_url())
        assert resp.status_code == 200
        assert app in resp.content.decode()

    def test_update(self, bmd_sessions, bmd_roles, make_client):
        resp = make_client(bmd_roles.team).get(bmd_sessions.dichotomous.get_update_url())
        assert resp.status_code == 200
        assert "bmds3Startup" in resp.content.decode()

    def test_update_legacy(self, bmd_sessions, bmd_roles, make_client):
        resp = make_client(bmd_roles.team).get(bmd_sessions.legacy.get_update_url())
        assert resp.status_code == 400

    def test_delete(self, bmd_data, bmd_sessions, bmd_roles, make_client):
        session = bmd_sessions.dichotomous
        client = make_client(bmd_roles.team)
        assert client.get(session.get_delete_url()).status_code == 200
        resp = client.post(session.get_delete_url())
        assert resp.status_code == 302
        assert resp.url == bmd_data.dichotomous.get_absolute_url()
        assert not models.Session.objects.filter(id=session.id).exists()

    @pytest.mark.parametrize("role", [None, "other"])
    def test_view_forbidden(self, bmd_sessions, bmd_roles, make_client, role):
        client = make_client(getattr(bmd_roles, role) if role else None)
        assert client.get(bmd_sessions.dichotomous.get_absolute_url()).status_code == 403

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_edit_forbidden(self, bmd_sessions, bmd_roles, make_client, role):
        client = make_client(getattr(bmd_roles, role) if role else None)
        session = bmd_sessions.dichotomous
        assert client.get(session.get_update_url()).status_code == 403
        assert client.get(session.get_delete_url()).status_code == 403
        assert client.post(session.get_delete_url()).status_code == 403
        assert models.Session.objects.filter(id=session.id).exists()
