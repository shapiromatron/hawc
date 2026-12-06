import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker

from hawc.apps.assessment.models import TimeSpentEditing

JSON = "?format=json"


@pytest.fixture
def time_spent(mgmt_data):
    """Time spent editing a study and a task."""
    return [
        baker.make(
            "assessment.TimeSpentEditing",
            assessment=mgmt_data.assessment,
            content_type=ContentType.objects.get_for_model(mgmt_data.study_1),
            object_id=mgmt_data.study_1.id,
            seconds=120,
        ),
        baker.make(
            "assessment.TimeSpentEditing",
            assessment=mgmt_data.assessment,
            content_type=ContentType.objects.get_for_model(mgmt_data.tasks.qa_1),
            object_id=mgmt_data.tasks.qa_1.id,
            seconds=30,
        ),
        # no time spent
        baker.make(
            "assessment.TimeSpentEditing",
            assessment=mgmt_data.assessment,
            content_type=ContentType.objects.get_for_model(mgmt_data.study_2),
            object_id=mgmt_data.study_2.id,
            seconds=0,
        ),
    ]


@pytest.mark.django_db
class TestMgmtViewSetTasks:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, mgmt_data, mgmt_roles, role, make_client):
        url = reverse("mgmt:api:assessment-tasks", args=(mgmt_data.assessment.id,)) + JSON
        resp = make_client(getattr(mgmt_roles, role), api=True).get(url)
        assert resp.status_code == 200
        assert len(resp.json()) == 8

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_denied(self, mgmt_data, mgmt_roles, role, make_client):
        url = reverse("mgmt:api:assessment-tasks", args=(mgmt_data.assessment.id,)) + JSON
        client = make_client(getattr(mgmt_roles, role) if role else None, api=True)
        assert client.get(url).status_code == 403

    def test_content(self, mgmt_data, mgmt_roles, make_client):
        url = reverse("mgmt:api:assessment-tasks", args=(mgmt_data.assessment.id,)) + JSON
        rows = make_client(mgmt_roles.team, api=True).get(url).json()
        # ordered by study and then type
        assert [r["task-type"] for r in rows[:4]] == [10, 20, 30, 40]
        assert [r["study-id"] for r in rows] == sorted(r["study-id"] for r in rows)
        row = next(r for r in rows if r["task-id"] == mgmt_data.tasks.extraction_1.id)
        assert row["task-status_display"] == "Started"
        assert row["task-owner_email"] == mgmt_data.owner.email

    def test_other_assessments_excluded(self, mgmt_data, mgmt_roles, make_client):
        other = baker.make("assessment.Assessment")
        baker.make("study.Study", assessment=other)
        url = reverse("mgmt:api:assessment-tasks", args=(mgmt_data.assessment.id,)) + JSON
        assert len(make_client(mgmt_roles.team, api=True).get(url).json()) == 8


@pytest.mark.django_db
class TestMgmtViewSetTimeSpent:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_success(self, mgmt_data, mgmt_roles, time_spent, role, make_client):
        url = reverse("mgmt:api:assessment-time-spent", args=(mgmt_data.assessment.id,)) + JSON
        resp = make_client(getattr(mgmt_roles, role), api=True).get(url)
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_denied(self, mgmt_data, mgmt_roles, role, make_client):
        url = reverse("mgmt:api:assessment-time-spent", args=(mgmt_data.assessment.id,)) + JSON
        client = make_client(getattr(mgmt_roles, role) if role else None, api=True)
        assert client.get(url).status_code == 403

    def test_content(self, mgmt_data, mgmt_roles, time_spent, make_client):
        url = reverse("mgmt:api:assessment-time-spent", args=(mgmt_data.assessment.id,)) + JSON
        rows = make_client(mgmt_roles.team, api=True).get(url).json()
        assert {(r["model"], r["seconds"]) for r in rows} == {
            ("study.study", 120),
            ("mgmt.task", 30),
        }
        assert {r["app"] for r in rows} == {"study", "mgmt"}

    def test_empty(self, mgmt_data, mgmt_roles, make_client):
        assert not TimeSpentEditing.objects.filter(assessment=mgmt_data.assessment).exists()
        url = reverse("mgmt:api:assessment-time-spent", args=(mgmt_data.assessment.id,)) + JSON
        assert make_client(mgmt_roles.team, api=True).get(url).json() == []
