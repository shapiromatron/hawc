from types import SimpleNamespace

import pytest
from django.urls import reverse
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.epiv2 import models

from .data import design_form_data, form_data

EDIT_ROW = "common/fragments/_object_edit_row.html"


@pytest.mark.django_db
class TestDesignViewSet:
    def test_read(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design-htmx", args=(epiv2_data.design.id, "read"))
        resp = make_client(epiv2_roles.reviewer, htmx=True).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epiv2/fragments/_design_table.html")
        assert "Population 1" in resp.content.decode()

    def test_update_get(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design-htmx", args=(epiv2_data.design.id, "update"))
        resp = make_client(epiv2_roles.team, htmx=True).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epiv2/fragments/_design_edit.html")

    def test_update_post(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design-htmx", args=(epiv2_data.design.id, "update"))
        client = make_client(epiv2_roles.team, htmx=True)
        resp = client.post(url, data=design_form_data(epiv2_data, summary="renamed"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epiv2/fragments/_design_table.html")
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "renamed"

    def test_update_invalid(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design-htmx", args=(epiv2_data.design.id, "update"))
        resp = make_client(epiv2_roles.team, htmx=True).post(url, data={"summary": ""})
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epiv2/fragments/_design_edit.html")
        assert resp.context["form"].errors
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "Population 1"

    @pytest.mark.parametrize("action", ["create", "delete", "clone", "unknown"])
    def test_unsupported_actions(self, epiv2_data, epiv2_roles, action, make_client):
        url = reverse("epiv2:design-htmx", args=(epiv2_data.design.id, action))
        resp = make_client(epiv2_roles.pm, htmx=True).post(url)
        assert resp.status_code == 404
        assert models.Design.objects.filter(id=epiv2_data.design.id).exists()


@pytest.mark.django_db
class TestChildViewSets:
    @pytest.fixture
    def client(self, epiv2_roles, make_client):
        return make_client(epiv2_roles.team, htmx=True)

    # data for each child; a second value for the field which is changed in update tests
    @pytest.fixture(
        params=[
            ("chemical", models.Chemical, "chemical", "name", "updated"),
            ("exposure", models.Exposure, "exposure", "name", "updated"),
            ("exposurelevel", models.ExposureLevel, "exposure_level", "name", "updated"),
            ("outcome", models.Outcome, "outcome", "endpoint", "updated"),
            ("adjustmentfactor", models.AdjustmentFactor, "factors", "name", "updated"),
            ("dataextraction", models.DataExtraction, "data_extraction", "units", "updated"),
        ],
        ids=["chemical", "exposure", "exposurelevel", "outcome", "adjustmentfactor", "extraction"],
    )
    def child(self, request, epiv2_data):
        name, model, attr, field, value = request.param
        templates = {
            "chemical": "chemical_row",
            "exposure": "exposure_row",
            "exposurelevel": "exposurelevel_row",
            "outcome": "outcome_row",
            "adjustmentfactor": "adjustment_factor_row",
            "dataextraction": "data_extraction_row",
        }
        return SimpleNamespace(
            name=name,
            model=model,
            template=f"epiv2/fragments/{templates[name]}.html",
            instance=getattr(epiv2_data, attr),
            field=field,
            value=value,
        )

    def _data(self, epiv2_data, child, prefix="new", **kw):
        overrides = {child.field: child.value} if prefix != "new" else {}
        if child.name == "chemical":
            overrides["dsstox"] = ""
        return form_data(epiv2_data, child.name, prefix=prefix, **{**overrides, **kw})

    def test_read(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "read"))
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert resp.context["model"] == child.name
        assert resp.context["app"] == "epiv2"

    def test_read_permissions(self, epiv2_data, epiv2_roles, make_client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "read"))
        assert make_client(epiv2_roles.reviewer, htmx=True).get(url).status_code == 200
        assert make_client(epiv2_roles.other, htmx=True).get(url).status_code == 403

    def test_create_get(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(epiv2_data.design.id, "create"))
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, EDIT_ROW)
        assert resp.context["form"].instance.design == epiv2_data.design

    def test_create_post(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(epiv2_data.design.id, "create"))
        n = child.model.objects.count()
        resp = client.post(url, data=self._data(epiv2_data, child))
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert child.model.objects.count() == n + 1
        assert resp.context["object"].design == epiv2_data.design

    def test_create_invalid(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(epiv2_data.design.id, "create"))
        n = child.model.objects.count()
        resp = client.post(url, data={})
        assert resp.status_code == 200
        assertTemplateUsed(resp, EDIT_ROW)
        assert resp.context["form"].errors
        assert child.model.objects.count() == n

    def test_update_get(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "update"))
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, EDIT_ROW)

    def test_update_post(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "update"))
        data = self._data(epiv2_data, child, prefix=child.instance.id)
        resp = client.post(url, data=data)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        child.instance.refresh_from_db()
        assert getattr(child.instance, child.field) == child.value

    def test_update_invalid(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "update"))
        before = getattr(child.instance, child.field)
        resp = client.post(url, data={})
        assert resp.status_code == 200
        assertTemplateUsed(resp, EDIT_ROW)
        assert resp.context["form"].errors
        child.instance.refresh_from_db()
        assert getattr(child.instance, child.field) == before

    def test_clone(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "clone"))
        n = child.model.objects.count()
        resp = client.post(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert child.model.objects.count() == n + 1
        assert resp.context["object"].id != child.instance.id

    def test_clone_requires_post(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "clone"))
        n = child.model.objects.count()
        assert client.get(url).status_code == 405
        assert child.model.objects.count() == n

    def test_delete_get(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "delete"))
        n = child.model.objects.count()
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, child.template)
        assert child.model.objects.count() == n

    def test_delete_post(self, epiv2_data, client, child):
        url = reverse(f"epiv2:{child.name}-htmx", args=(child.instance.id, "delete"))
        resp = client.post(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/fragments/_delete_rows.html")
        assert resp.context["attribute"] == child.name
        assert resp.context["id"] == child.instance.id
        assert not child.model.objects.filter(id=child.instance.id).exists()


@pytest.mark.django_db
class TestChildViewSetPermissions:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_edit_allowed(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role), htmx=True)
        chemical = epiv2_data.chemical
        for action in ("update", "delete"):
            url = reverse("epiv2:chemical-htmx", args=(chemical.id, action))
            assert client.get(url).status_code == 200
        url = reverse("epiv2:chemical-htmx", args=(epiv2_data.design.id, "create"))
        assert client.get(url).status_code == 200

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_edit_denied(self, epiv2_data, epiv2_roles, role, make_client):
        client = make_client(getattr(epiv2_roles, role) if role else None, htmx=True)
        chemical = epiv2_data.chemical
        for action in ("update", "delete", "clone"):
            url = reverse("epiv2:chemical-htmx", args=(chemical.id, action))
            assert client.post(url).status_code == 403
        url = reverse("epiv2:chemical-htmx", args=(epiv2_data.design.id, "create"))
        n = models.Chemical.objects.count()
        resp = client.post(url, data=form_data(epiv2_data, "chemical", dsstox=""))
        assert resp.status_code == 403
        assert models.Chemical.objects.count() == n
        assert models.Chemical.objects.filter(id=chemical.id).exists()

    def test_design_update_denied(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design-htmx", args=(epiv2_data.design.id, "update"))
        for user in (None, epiv2_roles.other, epiv2_roles.reviewer):
            client = make_client(user, htmx=True)
            assert client.get(url).status_code == 403
            assert client.post(url, data=design_form_data(epiv2_data)).status_code == 403
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "Population 1"

    def test_design_read(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design-htmx", args=(epiv2_data.design.id, "read"))
        assert make_client(epiv2_roles.reviewer, htmx=True).get(url).status_code == 200
        assert make_client(epiv2_roles.other, htmx=True).get(url).status_code == 403
        assert make_client(htmx=True).get(url).status_code == 403
