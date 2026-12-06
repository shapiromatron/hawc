import pytest
from django.urls import reverse

from .test_views import ACTIONS, dashboard


def check_login_redirect(resp):
    assert resp.status_code == 302
    assert resp.url.startswith("/admin/login/")


@pytest.fixture
def urls(admin_data, make_revisions):
    make_revisions(10)
    return {
        "swagger": reverse("swagger"),
        "dashboard": dashboard(),
        "media_preview": reverse("admin_media_preview"),
        **{action: dashboard(action) for action in ACTIONS},
    }


@pytest.mark.django_db
class TestStaffViews:
    """All views are for staff members only."""

    @pytest.mark.parametrize("role", ["admin", "staff"])
    @pytest.mark.parametrize("name", ["swagger", "dashboard", "media_preview", *ACTIONS])
    def test_success(self, media_root, roles, urls, name, role, make_client):
        client = make_client(getattr(roles, role), htmx=name in ACTIONS)
        assert client.get(urls[name]).status_code == 200

    @pytest.mark.parametrize("role", [None, "user"])
    @pytest.mark.parametrize("name", ["swagger", "dashboard", "media_preview", *ACTIONS])
    def test_failure(self, media_root, roles, urls, name, role, make_client):
        client = make_client(getattr(roles, role) if role else None)
        check_login_redirect(client.get(urls[name]))

    def test_inactive_staff(self, media_root, roles, urls, make_client):
        roles.staff.is_active = False
        roles.staff.save()
        client = make_client()
        assert client.login(username=roles.staff.email, password="") is False


@pytest.mark.django_db
class TestOpenApi:
    def test_staff_only(self, roles, make_client):
        url = reverse("openapi")
        assert make_client(roles.admin).get(url).status_code == 200
        assert make_client().get(url).status_code in (302, 401, 403)
