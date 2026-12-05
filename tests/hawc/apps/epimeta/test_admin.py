import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestEpiMetaAdmin:
    @pytest.mark.parametrize("model", ["metaprotocol", "metaresult", "singleresult"])
    def test_changelist(self, meta_data, meta_roles, model, make_client):
        client = make_client(meta_roles.admin)
        resp = client.get(reverse(f"admin:epimeta_{model}_changelist"))
        assert resp.status_code == 200

    def test_protocol_search(self, meta_data, meta_roles, make_client):
        client = make_client(meta_roles.admin)
        url = reverse("admin:epimeta_metaprotocol_changelist") + "?q=Protocol"
        assert client.get(url).status_code == 200

    @pytest.mark.parametrize(
        ("model", "attr"),
        [("metaprotocol", "protocol"), ("metaresult", "result")],
    )
    def test_change_form(self, meta_data, meta_roles, model, attr, make_client):
        client = make_client(meta_roles.admin)
        obj = getattr(meta_data, attr)
        resp = client.get(reverse(f"admin:epimeta_{model}_change", args=(obj.pk,)))
        assert resp.status_code == 200

    def test_single_result_change_form(self, meta_data, meta_roles, make_client):
        client = make_client(meta_roles.admin)
        url = reverse("admin:epimeta_singleresult_change", args=(meta_data.singles[0].pk,))
        assert client.get(url).status_code == 200

    def test_non_staff_denied(self, meta_data, meta_roles, make_client):
        client = make_client(meta_roles.pm)
        resp = client.get(reverse("admin:epimeta_metaprotocol_changelist"))
        assert resp.status_code == 302  # redirected to admin login
