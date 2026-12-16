import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestTermAdmin:
    def test_changelist(self, ehv, users, make_client):
        resp = make_client(users.admin).get(reverse("admin:vocab_term_changelist"))
        assert resp.status_code == 200

    def test_changelist_filter_and_search(self, ehv, toxrefdb, users, make_client):
        client = make_client(users.admin)
        url = reverse("admin:vocab_term_changelist") + "?namespace__exact=2&q=dysplasia"
        resp = client.get(url)
        assert resp.status_code == 200
        assert [t.name for t in resp.context["cl"].result_list] == ["dysplasia"]

    def test_change_form(self, ehv, users, make_client):
        url = reverse("admin:vocab_term_change", args=(ehv.system.id,))
        assert make_client(users.admin).get(url).status_code == 200

    def test_delete_not_allowed(self, ehv, users, make_client):
        client = make_client(users.admin)
        url = reverse("admin:vocab_term_delete", args=(ehv.system.id,))
        assert client.get(url).status_code == 403
        change = reverse("admin:vocab_term_change", args=(ehv.system.id,))
        assert b"deletelink" not in client.get(change).content

    def test_non_staff_denied(self, ehv, users, make_client):
        resp = make_client(users.user).get(reverse("admin:vocab_term_changelist"))
        assert resp.status_code == 302  # redirected to admin login
