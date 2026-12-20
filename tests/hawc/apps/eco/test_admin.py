import pytest
from django.contrib.admin import site
from django.urls import reverse
from model_bakery import baker

from hawc.apps.eco import admin, models


@pytest.mark.django_db
class TestEcoAdmin:
    @pytest.mark.parametrize(
        "model",
        ["state", "vocab", "design", "cause", "effect", "result", "nestedterm"],
    )
    def test_changelist(self, eco_data, eco_roles, model, make_client):
        client = make_client(eco_roles.admin)
        resp = client.get(reverse(f"admin:eco_{model}_changelist"))
        assert resp.status_code == 200

    @pytest.mark.parametrize("model", ["design", "cause", "effect", "result"])
    def test_change_form(self, eco_data, eco_roles, model, make_client):
        client = make_client(eco_roles.admin)
        obj = getattr(eco_data, model)
        resp = client.get(reverse(f"admin:eco_{model}_change", args=(obj.pk,)))
        assert resp.status_code == 200

    def test_result_inline_edit_link(self, eco_data):
        inline = admin.ResultInlineAdmin(models.Effect, site)
        link = inline.edit_link(eco_data.result)
        assert str(eco_data.result.pk) in link

    def test_search(self, eco_data, eco_roles, make_client):
        baker.make("eco.State", code="CA", name="California")
        client = make_client(eco_roles.admin)
        resp = client.get(reverse("admin:eco_state_changelist"), {"q": "Calif"})
        assert resp.status_code == 200
        assert b"California" in resp.content
        assert b"North Carolina" not in resp.content
