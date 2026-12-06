import pytest
from django.contrib.admin import site
from django.urls import reverse

from hawc.apps.summary import admin, constants, models


@pytest.mark.django_db
class TestSummaryAdmin:
    @pytest.mark.parametrize("model", ["visual", "summarytable"])
    def test_changelist(self, summary_data, summary_roles, make_visual, model, make_client):
        make_visual(constants.VisualType.PRISMA)
        client = make_client(summary_roles.admin)
        resp = client.get(reverse(f"admin:summary_{model}_changelist"))
        assert resp.status_code == 200

    def test_change_form(self, summary_data, summary_roles, make_visual, make_client):
        visual = make_visual(constants.VisualType.PRISMA)
        client = make_client(summary_roles.admin)
        assert (
            client.get(reverse("admin:summary_visual_change", args=(visual.pk,))).status_code == 200
        )
        url = reverse("admin:summary_summarytable_change", args=(summary_data.table.pk,))
        assert client.get(url).status_code == 200

    def test_search(self, summary_data, summary_roles, make_visual, make_client):
        make_visual(constants.VisualType.PRISMA)
        make_visual(constants.VisualType.PLOTLY)
        client = make_client(summary_roles.admin)
        resp = client.get(reverse("admin:summary_visual_changelist"), {"q": "prisma"})
        assert resp.status_code == 200
        assert resp.context["cl"].result_count == 1

    def test_non_staff_denied(self, summary_data, summary_roles, make_client):
        client = make_client(summary_roles.pm)
        resp = client.get(reverse("admin:summary_visual_changelist"))
        assert resp.status_code == 302

    def test_show_url(self, summary_data, make_visual):
        visual = make_visual(constants.VisualType.PRISMA)
        link = admin.VisualAdmin(models.Visual, site).show_url(visual)
        assert link == f"<a href='{visual.get_absolute_url()}'>{visual.id}</a>"
