import pytest
from django.urls import reverse
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.mgmt import constants
from hawc.apps.mgmt.models import Task

DETAIL = "mgmt/fragments/task_detail.html"
FORM = "mgmt/fragments/task_form.html"


@pytest.mark.django_db
class TestTaskViewSet:
    def _url(self, task, action):
        return reverse("mgmt:task-htmx", args=(task.pk, action))

    def _data(self, task, **kw):
        data = {"owner": "", "status": constants.TaskStatus.NOT_STARTED, "due_date": ""}
        data.update(kw)
        return {f"task-{task.pk}-{k}": v for k, v in data.items()}

    def test_read(self, mgmt_data, mgmt_roles, make_client):
        task = mgmt_data.tasks.extraction_1
        resp = make_client(mgmt_roles.team, htmx=True).get(self._url(task, "read"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, DETAIL)
        content = resp.content.decode()
        assert "Data Extraction" in content
        assert "Started" in content
        assert "bg-warning" in content  # overdue

    def test_read_not_overdue(self, mgmt_data, mgmt_roles, make_client):
        resp = make_client(mgmt_roles.team, htmx=True).get(self._url(mgmt_data.tasks.qa_1, "read"))
        assert "bg-warning" not in resp.content.decode()

    def test_update_get(self, mgmt_data, mgmt_roles, make_client):
        task = mgmt_data.tasks.extraction_1
        resp = make_client(mgmt_roles.team, htmx=True).get(self._url(task, "update"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, FORM)
        assert resp.context["form"].instance == task

    def test_update_post(self, mgmt_data, mgmt_roles, make_client):
        task = mgmt_data.tasks.qa_1
        data = self._data(
            task,
            owner=mgmt_roles.team.id,
            status=constants.TaskStatus.STARTED,
            due_date="2030-01-02",
        )
        resp = make_client(mgmt_roles.team, htmx=True).post(self._url(task, "update"), data=data)
        assert resp.status_code == 200
        assertTemplateUsed(resp, DETAIL)
        task.refresh_from_db()
        assert task.owner == mgmt_roles.team
        assert task.status == constants.TaskStatus.STARTED
        assert task.open is True
        assert task.due_date.date().isoformat() == "2030-01-02"

    def test_update_invalid(self, mgmt_data, mgmt_roles, make_client):
        task = mgmt_data.tasks.qa_1
        data = self._data(task, status="999")
        resp = make_client(mgmt_roles.team, htmx=True).post(self._url(task, "update"), data=data)
        assert resp.status_code == 200
        assertTemplateUsed(resp, FORM)
        assert "status" in resp.context["form"].errors
        assert Task.objects.get(pk=task.pk).status == constants.TaskStatus.NOT_STARTED

    def test_update_owner_not_on_team(self, mgmt_data, mgmt_roles, make_client):
        task = mgmt_data.tasks.qa_1
        data = self._data(task, owner=mgmt_roles.other.id)
        resp = make_client(mgmt_roles.team, htmx=True).post(self._url(task, "update"), data=data)
        assertTemplateUsed(resp, FORM)
        assert "owner" in resp.context["form"].errors

    @pytest.mark.parametrize("action", ["create", "delete", "clone", "unknown"])
    def test_unsupported_actions(self, mgmt_data, mgmt_roles, make_client, action):
        task = mgmt_data.tasks.qa_1
        resp = make_client(mgmt_roles.pm, htmx=True).post(self._url(task, action))
        assert resp.status_code == 404
        assert Task.objects.filter(pk=task.pk).exists()
