from types import SimpleNamespace

import pytest
from django.urls import reverse
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.eco import models

from .test_views import design_data


@pytest.mark.django_db
class TestDesignViewSet:
    def test_read(self, eco_data, eco_roles, make_client):
        url = reverse("eco:design-htmx", args=(eco_data.design.id, "read"))
        client = make_client(eco_roles.reviewer, htmx=True)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "eco/fragments/_design_table.html")

    def test_update_get(self, eco_data, eco_roles, make_client):
        url = reverse("eco:design-htmx", args=(eco_data.design.id, "update"))
        resp = make_client(eco_roles.team, htmx=True).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "eco/fragments/_design_edit.html")

    def test_update_post(self, eco_data, eco_roles, make_client):
        url = reverse("eco:design-htmx", args=(eco_data.design.id, "update"))
        client = make_client(eco_roles.team, htmx=True)
        resp = client.post(url, data=design_data(eco_data, name="renamed"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "eco/fragments/_design_table.html")
        eco_data.design.refresh_from_db()
        assert eco_data.design.name == "renamed"

    def test_update_invalid(self, eco_data, eco_roles, make_client):
        url = reverse("eco:design-htmx", args=(eco_data.design.id, "update"))
        client = make_client(eco_roles.team, htmx=True)
        resp = client.post(url, data={"name": ""})
        assert resp.status_code == 200
        assertTemplateUsed(resp, "eco/fragments/_design_edit.html")
        assert resp.context["form"].errors


@pytest.mark.django_db
class TestChildViewSets:
    @pytest.fixture
    def client(self, eco_roles, make_client):
        return make_client(eco_roles.team, htmx=True)

    def _cause_data(self, eco_data, prefix="new", **kw):
        data = {
            "name": "cause",
            "term": eco_data.terms.child.id,
            "level": "level",
            "level_units": "grams",
            "duration": "10 days",
            "as_reported": "not reported",
        }
        data.update(kw)
        return {f"cause-{prefix}-{k}": v for k, v in data.items()}

    def _effect_data(self, eco_data, prefix="new", **kw):
        data = {
            "name": "effect",
            "term": eco_data.terms.other.id,
            "units": "grams",
            "as_reported": "not reported",
        }
        data.update(kw)
        return {f"effect-{prefix}-{k}": v for k, v in data.items()}

    def _result_data(self, eco_data, prefix="new", **kw):
        data = {
            "name": "result",
            "cause": eco_data.cause.id,
            "effect": eco_data.effect.id,
            "sort_order": 3,
            "relationship_direction": 0,
            "modifying_factors": "none,reported",
            "variability": eco_data.vocab.variability.id,
            "statistical_sig_type": eco_data.vocab.sig_type.id,
        }
        data.update(kw)
        return {f"result-{prefix}-{k}": v for k, v in data.items()}

    @pytest.fixture(
        params=[
            ("cause", models.Cause, "eco/fragments/cause_row.html"),
            ("effect", models.Effect, "eco/fragments/effect_row.html"),
            ("result", models.Result, "eco/fragments/result_row.html"),
        ],
        ids=["cause", "effect", "result"],
    )
    def child(self, request, eco_data):
        name, model, template = request.param
        return SimpleNamespace(
            name=name,
            model=model,
            template=template,
            instance=getattr(eco_data, name),
            data=getattr(self, f"_{name}_data"),
        )

    def test_read(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(child.instance.id, "read"))
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert resp.context["model"] == child.name
        assert resp.context["app"] == "eco"

    def test_create_get(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(eco_data.design.id, "create"))
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/fragments/_object_edit_row.html")

    def test_create_post(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(eco_data.design.id, "create"))
        n = child.model.objects.count()
        resp = client.post(url, data=child.data(eco_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert child.model.objects.count() == n + 1
        assert f"{child.name}-{resp.context['object'].id}" in resp.content.decode()

    def test_create_invalid(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(eco_data.design.id, "create"))
        n = child.model.objects.count()
        resp = client.post(url, data={})
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/fragments/_object_edit_row.html")
        assert resp.context["form"].errors
        assert child.model.objects.count() == n

    def test_update_get(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(child.instance.id, "update"))
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/fragments/_object_edit_row.html")

    def test_update_post(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(child.instance.id, "update"))
        data = child.data(eco_data, prefix=child.instance.id, name="updated")
        resp = client.post(url, data=data)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        child.instance.refresh_from_db()
        assert child.instance.name == "updated"

    def test_update_invalid(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(child.instance.id, "update"))
        resp = client.post(url, data={})
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/fragments/_object_edit_row.html")
        assert resp.context["form"].errors

    def test_clone(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(child.instance.id, "clone"))
        n = child.model.objects.count()
        resp = client.post(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert child.model.objects.count() == n + 1
        assert resp.context["object"].id != child.instance.id

    def test_delete_get(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(child.instance.id, "delete"))
        n = child.model.objects.count()
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert child.model.objects.count() == n

    def test_delete_post(self, eco_data, client, child):
        url = reverse(f"eco:{child.name}-htmx", args=(child.instance.id, "delete"))
        resp = client.post(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/fragments/_delete_rows.html")
        assert not child.model.objects.filter(id=child.instance.id).exists()
