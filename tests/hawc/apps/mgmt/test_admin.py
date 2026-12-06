import pytest
from django.contrib.admin import site
from django.urls import reverse

from hawc.apps.mgmt import admin
from hawc.apps.mgmt.models import Task


@pytest.mark.django_db
class TestTaskAdmin:
    def test_registered(self):
        assert isinstance(site._registry[Task], admin.TaskAdmin)

    def test_changelist(self, mgmt_data, mgmt_roles, make_client):
        client = make_client(mgmt_roles.admin)
        resp = client.get(reverse("admin:mgmt_task_changelist"))
        assert resp.status_code == 200
        assert resp.context["cl"].result_count == 8

    def test_search_by_owner(self, mgmt_data, mgmt_roles, make_client):
        client = make_client(mgmt_roles.admin)
        url = reverse("admin:mgmt_task_changelist")
        resp = client.get(url, {"q": mgmt_data.owner.last_name})
        assert set(resp.context["cl"].result_list) == {
            mgmt_data.tasks.extraction_1,
            mgmt_data.tasks.prep_2,
        }
        resp = client.get(url, {"q": mgmt_data.owner.email})
        assert resp.context["cl"].result_count == 2
        assert client.get(url, {"q": "nobody"}).context["cl"].result_count == 0

    def test_change_form(self, mgmt_data, mgmt_roles, make_client):
        client = make_client(mgmt_roles.admin)
        url = reverse("admin:mgmt_task_change", args=(mgmt_data.tasks.extraction_1.pk,))
        assert client.get(url).status_code == 200

    def test_non_staff_denied(self, mgmt_data, mgmt_roles, make_client):
        resp = make_client(mgmt_roles.pm).get(reverse("admin:mgmt_task_changelist"))
        assert resp.status_code == 302
