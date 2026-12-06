import pytest
from django.contrib.admin import site
from django.urls import reverse

from hawc.apps.bmd import admin, models


@pytest.mark.django_db
class TestSessionAdmin:
    def test_registered(self):
        assert isinstance(site._registry[models.Session], admin.SessionAdmin)

    def test_changelist(self, session, executed, bmd_roles, make_client):
        client = make_client(bmd_roles.admin)
        resp = client.get(reverse("admin:bmd_session_changelist"))
        assert resp.status_code == 200
        assert {s.id for s in resp.context["cl"].result_list} == {session.id, executed.id}

    def test_changelist_filter(self, session, executed, bmd_roles, make_client):
        client = make_client(bmd_roles.admin)
        url = reverse("admin:bmd_session_changelist")
        resp = client.get(url, {"active__exact": "1"})
        assert resp.status_code == 200
        assert list(resp.context["cl"].result_list) == []
        resp = client.get(url, {"version": session.version})
        assert len(resp.context["cl"].result_list) == 2

    def test_change_form(self, session, bmd_roles, make_client):
        client = make_client(bmd_roles.admin)
        resp = client.get(reverse("admin:bmd_session_change", args=(session.pk,)))
        assert resp.status_code == 200

    def test_non_staff_denied(self, session, bmd_roles, make_client):
        resp = make_client(bmd_roles.pm).get(reverse("admin:bmd_session_changelist"))
        assert resp.status_code == 302
