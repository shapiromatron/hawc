import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestInvitroAdmin:
    @pytest.mark.parametrize(
        "model",
        ["ivchemical", "ivcelltype", "ivexperiment", "ivendpoint", "ivendpointcategory"],
    )
    def test_changelist(self, iv_data, iv_roles, model, make_client):
        client = make_client(iv_roles.admin)
        resp = client.get(reverse(f"admin:invitro_{model}_changelist"))
        assert resp.status_code == 200

    @pytest.mark.parametrize(
        ("model", "attr"),
        [
            ("ivchemical", "chemical"),
            ("ivcelltype", "cell_type"),
            ("ivexperiment", "experiment"),
            ("ivendpoint", "endpoint"),
            ("ivendpointcategory", "category"),
        ],
    )
    def test_change_form(self, iv_data, iv_roles, model, attr, make_client):
        client = make_client(iv_roles.admin)
        obj = getattr(iv_data, attr)
        resp = client.get(reverse(f"admin:invitro_{model}_change", args=(obj.pk,)))
        assert resp.status_code == 200

    def test_non_staff_denied(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.pm)
        resp = client.get(reverse("admin:invitro_ivchemical_changelist"))
        assert resp.status_code == 302  # redirected to admin login
