import pytest
from django.urls import reverse

from hawc.apps.bmd import constants
from hawc.apps.bmd.models import Session


@pytest.mark.django_db
class TestSessionCreate:
    @pytest.mark.parametrize(
        ("attr", "dtype"),
        [("continuous", "C"), ("dichotomous", "D"), ("dichotomous_cancer", "D")],
    )
    def test_create(self, bmd_data, bmd_roles, make_client, attr, dtype):
        endpoint = getattr(bmd_data, attr)
        url = reverse("bmd:session_create", args=(endpoint.id,))
        resp = make_client(bmd_roles.team).get(url)
        session = Session.objects.get(endpoint=endpoint)
        assert resp.status_code == 302
        assert resp.url == session.get_update_url()
        assert session.get_settings().dtype == dtype

    def test_follow_redirect(self, bmd_data, bmd_roles, make_client):
        url = reverse("bmd:session_create", args=(bmd_data.continuous.id,))
        resp = make_client(bmd_roles.team).get(url, follow=True)
        assert resp.status_code == 200
        assert resp.context["config"]["app"] == "bmds3Startup"

    @pytest.mark.parametrize("attr", ["not_reported"])
    def test_unsupported_data_type(self, bmd_data, bmd_roles, make_client, attr):
        url = reverse("bmd:session_create", args=(getattr(bmd_data, attr).id,))
        resp = make_client(bmd_roles.team).get(url)
        assert resp.status_code == 400
        assert not Session.objects.exists()

    def test_not_found(self, bmd_roles, make_client):
        resp = make_client(bmd_roles.team).get("/bmd/endpoint/999999/create/")
        assert resp.status_code == 404


@pytest.mark.django_db
class TestSessionList:
    def test_list(self, bmd_data, bmd_roles, session, make_client):
        other = Session.create_new(bmd_data.dichotomous)
        url = reverse("bmd:session_list", args=(bmd_data.continuous.id,))
        resp = make_client(bmd_roles.reviewer).get(url)
        assert resp.status_code == 200
        assert list(resp.context["object_list"]) == [session]
        assert other not in resp.context["object_list"]
        assert session.get_absolute_url() in resp.content.decode()

    def test_empty(self, bmd_data, bmd_roles, make_client):
        url = reverse("bmd:session_list", args=(bmd_data.continuous.id,))
        resp = make_client(bmd_roles.reviewer).get(url)
        assert list(resp.context["object_list"]) == []
        assert "No BMD modeling sessions available" in resp.content.decode()

    def test_create_link_only_for_editors(self, bmd_data, bmd_roles, session, make_client):
        url = reverse("bmd:session_list", args=(bmd_data.continuous.id,))
        create_url = reverse("bmd:session_create", args=(bmd_data.continuous.id,))
        assert create_url in make_client(bmd_roles.team).get(url).content.decode()
        assert create_url not in make_client(bmd_roles.reviewer).get(url).content.decode()


@pytest.mark.django_db
class TestSessionDetail:
    def test_bmds3(self, bmd_data, bmd_roles, executed, make_client):
        resp = make_client(bmd_roles.reviewer).get(executed.get_absolute_url())
        assert resp.status_code == 200
        config = resp.context["config"]
        assert config["app"] == "bmds3Startup"
        assert config["data"] == {
            "edit": False,
            "session_url": executed.get_api_url(),
            "csrf": None,
            "is_staff": False,
        }

    def test_bmds3_staff(self, bmd_roles, executed, make_client):
        resp = make_client(bmd_roles.admin).get(executed.get_absolute_url())
        assert resp.context["config"]["data"]["is_staff"] is True

    def test_bmds2(self, bmd_data, bmd_roles, legacy_session, make_client):
        resp = make_client(bmd_roles.reviewer).get(legacy_session.get_absolute_url())
        assert resp.status_code == 200
        config = resp.context["config"]
        assert config["app"] == "bmds2Startup"
        assert config["data"] == {
            "editMode": False,
            "assessment_id": bmd_data.assessment.id,
            "bmds_version": "BMDS270",
            "endpoint_id": bmd_data.continuous.id,
            "session_url": legacy_session.get_api_url(),
            "csrf": None,
        }


@pytest.mark.django_db
class TestSessionUpdate:
    def test_bmds3(self, bmd_roles, executed, make_client):
        resp = make_client(bmd_roles.team).get(executed.get_update_url())
        assert resp.status_code == 200
        config = resp.context["config"]
        assert config["app"] == "bmds3Startup"
        assert config["data"]["edit"] is True
        assert config["data"]["session_url"] == executed.get_api_url()
        assert config["data"]["csrf"]

    def test_bmds2_unsupported(self, bmd_roles, legacy_session, make_client):
        resp = make_client(bmd_roles.team).get(legacy_session.get_update_url())
        assert resp.status_code == 400


@pytest.mark.django_db
class TestSessionDelete:
    def test_get(self, bmd_roles, executed, make_client):
        resp = make_client(bmd_roles.team).get(executed.get_delete_url())
        assert resp.status_code == 200
        assert "bmd/session_confirm_delete.html" in [t.name for t in resp.templates]
        assert resp.context["config"]["data"]["edit"] is False

    def test_delete(self, bmd_data, bmd_roles, executed, make_client):
        resp = make_client(bmd_roles.team).post(executed.get_delete_url())
        assert resp.status_code == 302
        assert resp.url == bmd_data.continuous.get_absolute_url()
        assert not Session.objects.filter(id=executed.id).exists()

    def test_delete_legacy(self, bmd_data, bmd_roles, legacy_session, make_client):
        # legacy sessions may be deleted
        resp = make_client(bmd_roles.team).get(legacy_session.get_delete_url())
        assert resp.status_code == 200
        assert resp.context["config"]["app"] == "bmds2Startup"
        assert make_client(bmd_roles.team).post(legacy_session.get_delete_url()).status_code == 302
        assert not Session.objects.filter(id=legacy_session.id).exists()


@pytest.mark.django_db
def test_created_session_uses_default_inputs(bmd_data, bmd_roles, make_client):
    url = reverse("bmd:session_create", args=(bmd_data.dichotomous.id,))
    make_client(bmd_roles.pm).get(url)
    session = Session.objects.get(endpoint=bmd_data.dichotomous)
    assert session.get_settings() == constants.BmdInputSettings.create_default(bmd_data.dichotomous)
