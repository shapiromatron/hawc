import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_admin(bmd_sessions, bmd_roles, make_client):
    client = make_client(bmd_roles.admin)
    assert client.get(reverse("admin:bmd_session_changelist")).status_code == 200
    url = reverse("admin:bmd_session_change", args=(bmd_sessions.dichotomous.id,))
    assert client.get(url).status_code == 200
