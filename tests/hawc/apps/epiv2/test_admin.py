import pytest
from django.contrib.admin import site
from django.urls import reverse

from hawc.apps.epiv2 import admin, models


@pytest.mark.django_db
class TestEpiV2Admin:
    @pytest.mark.parametrize(
        "model",
        [
            "design",
            "chemical",
            "exposure",
            "exposurelevel",
            "outcome",
            "adjustmentfactor",
            "dataextraction",
        ],
    )
    def test_changelist(self, epiv2_data, epiv2_roles, model, make_client):
        client = make_client(epiv2_roles.admin)
        assert client.get(reverse(f"admin:epiv2_{model}_changelist")).status_code == 200

    @pytest.mark.parametrize(
        ("model", "attr"),
        [
            ("design", "design"),
            ("chemical", "chemical"),
            ("exposure", "exposure"),
            ("exposurelevel", "exposure_level"),
            ("outcome", "outcome"),
            ("adjustmentfactor", "factors"),
            ("dataextraction", "data_extraction"),
        ],
    )
    def test_change_form(self, epiv2_data, epiv2_roles, model, attr, make_client):
        client = make_client(epiv2_roles.admin)
        obj = getattr(epiv2_data, attr)
        assert client.get(reverse(f"admin:epiv2_{model}_change", args=(obj.pk,))).status_code == 200

    def test_design_search_and_filter(self, epiv2_data, epiv2_roles, make_client):
        client = make_client(epiv2_roles.admin)
        url = reverse("admin:epiv2_design_changelist")
        resp = client.get(url, {"q": "Population 1"})
        assert list(resp.context["cl"].result_list) == [epiv2_data.design]
        resp = client.get(url, {"q": "nothing"})
        assert list(resp.context["cl"].result_list) == []
        resp = client.get(url, {"study_design__exact": "CC"})
        assert list(resp.context["cl"].result_list) == []

    def test_design_admin_inlines(self):
        design_admin = site._registry[models.Design]
        assert isinstance(design_admin, admin.DesignAdmin)
        assert len(design_admin.inlines) == 6

    def test_design_queryset_select_related(self, epiv2_data, epiv2_roles, make_client):
        client = make_client(epiv2_roles.admin)
        resp = client.get(reverse("admin:epiv2_design_changelist"))
        (design,) = resp.context["cl"].result_list
        assert "study" in design._state.fields_cache

    def test_non_staff_denied(self, epiv2_data, epiv2_roles, make_client):
        resp = make_client(epiv2_roles.pm).get(reverse("admin:epiv2_design_changelist"))
        assert resp.status_code == 302
