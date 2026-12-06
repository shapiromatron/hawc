import pytest
from django.urls import reverse

from hawc.apps.mgmt import constants

TEAM_OR_HIGHER = ["admin", "pm", "team"]
NOT_TEAM = [None, "other", "reviewer"]


@pytest.mark.django_db
class TestUserTaskListPermissions:
    def test_login_required(self, mgmt_roles, make_client):
        url = reverse("mgmt:user-task-list")
        assert make_client().get(url).status_code == 302
        for role in ["admin", "pm", "team", "reviewer", "other"]:
            assert make_client(getattr(mgmt_roles, role)).get(url).status_code == 200


@pytest.mark.django_db
class TestAssessmentViewPermissions:
    @pytest.mark.parametrize(
        "name", ["mgmt:task-dashboard", "mgmt:task-list", "mgmt:assessment-analytics"]
    )
    @pytest.mark.parametrize("role", TEAM_OR_HIGHER)
    def test_success(self, mgmt_data, mgmt_roles, name, role, make_client):
        url = reverse(name, args=(mgmt_data.assessment.id,))
        assert make_client(getattr(mgmt_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize(
        "name", ["mgmt:task-dashboard", "mgmt:task-list", "mgmt:assessment-analytics"]
    )
    @pytest.mark.parametrize("role", NOT_TEAM)
    def test_failure(self, mgmt_data, mgmt_roles, name, role, make_client):
        url = reverse(name, args=(mgmt_data.assessment.id,))
        client = make_client(getattr(mgmt_roles, role) if role else None)
        assert client.get(url).status_code == 403

    @pytest.mark.parametrize("action", ["time_series", "time_spent", "overview"])
    def test_analytics_fragments(self, mgmt_data, mgmt_roles, action, make_client):
        url = reverse("mgmt:assessment-analytics", args=(mgmt_data.assessment.id,))
        for role in TEAM_OR_HIGHER:
            client = make_client(getattr(mgmt_roles, role), htmx=True)
            assert client.get(url, {"action": action}).status_code == 200
        for role in NOT_TEAM:
            client = make_client(getattr(mgmt_roles, role) if role else None, htmx=True)
            assert client.get(url, {"action": action}).status_code == 403

    def test_public_assessment_still_requires_team(self, mgmt_data, mgmt_roles, make_client):
        mgmt_data.assessment.public = True
        mgmt_data.assessment.save()
        url = reverse("mgmt:task-dashboard", args=(mgmt_data.assessment.id,))
        assert make_client(mgmt_roles.other).get(url).status_code == 403


@pytest.mark.django_db
class TestTaskViewSetPermissions:
    @pytest.mark.parametrize("action", ["read", "update"])
    @pytest.mark.parametrize("role", TEAM_OR_HIGHER)
    def test_success(self, mgmt_data, mgmt_roles, action, role, make_client):
        url = reverse("mgmt:task-htmx", args=(mgmt_data.tasks.qa_1.pk, action))
        client = make_client(getattr(mgmt_roles, role), htmx=True)
        assert client.get(url).status_code == 200

    @pytest.mark.parametrize("action", ["read", "update"])
    @pytest.mark.parametrize("role", NOT_TEAM)
    def test_failure(self, mgmt_data, mgmt_roles, action, role, make_client):
        task = mgmt_data.tasks.qa_1
        url = reverse("mgmt:task-htmx", args=(task.pk, action))
        client = make_client(getattr(mgmt_roles, role) if role else None, htmx=True)
        assert client.get(url).status_code == 403

    @pytest.mark.parametrize("role", NOT_TEAM)
    def test_update_denied_does_not_modify(self, mgmt_data, mgmt_roles, role, make_client):
        task = mgmt_data.tasks.qa_1
        url = reverse("mgmt:task-htmx", args=(task.pk, "update"))
        data = {f"task-{task.pk}-status": constants.TaskStatus.STARTED}
        client = make_client(getattr(mgmt_roles, role) if role else None, htmx=True)
        assert client.post(url, data=data).status_code == 403
        task.refresh_from_db()
        assert task.status == constants.TaskStatus.NOT_STARTED
