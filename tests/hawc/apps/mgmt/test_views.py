import pytest
from django.urls import reverse
from model_bakery import baker
from pytest_django.asserts import assertTemplateNotUsed, assertTemplateUsed

from hawc.apps.mgmt import constants, views
from hawc.apps.mgmt.models import Task

NOT_REPORTED = 12


@pytest.fixture
def incomplete_review(mgmt_data, mgmt_roles):
    """An active risk of bias review by the team member, with an incomplete score."""
    metric = baker.make(
        "riskofbias.RiskOfBiasMetric",
        domain__assessment=mgmt_data.assessment,
        responses=1,
        required_animal=True,
    )
    review = baker.make(
        "riskofbias.RiskOfBias",
        study=mgmt_data.study_1,
        author=mgmt_roles.team,
        active=True,
        final=False,
    )
    review.scores.update_or_create(
        metric=metric, defaults=dict(score=NOT_REPORTED, is_default=True, notes="")
    )
    return review


@pytest.mark.django_db
class TestIncompleteRobReviews:
    def test_incomplete(self, mgmt_data, mgmt_roles, incomplete_review):
        assert views.incomplete_rob_reviews(mgmt_roles.team, None) == [incomplete_review]
        assert views.incomplete_rob_reviews(mgmt_roles.team, mgmt_data.assessment) == [
            incomplete_review
        ]

    def test_other_users(self, mgmt_roles, incomplete_review):
        assert views.incomplete_rob_reviews(mgmt_roles.pm, None) == []

    def test_other_assessment(self, incomplete_review, mgmt_roles):
        other = baker.make("assessment.Assessment")
        assert views.incomplete_rob_reviews(mgmt_roles.team, other) == []

    def test_complete_reviews_excluded(self, mgmt_roles, incomplete_review):
        incomplete_review.scores.update(notes="explained")
        assert views.incomplete_rob_reviews(mgmt_roles.team, None) == []

    def test_inactive_reviews_excluded(self, mgmt_roles, incomplete_review):
        incomplete_review.active = False
        incomplete_review.save()
        assert views.incomplete_rob_reviews(mgmt_roles.team, None) == []


@pytest.mark.django_db
class TestStartedMixins:
    def test_preparation_started(self, mgmt_data, mgmt_roles):
        task = mgmt_data.tasks.prep_1
        task.status = constants.TaskStatus.NOT_STARTED
        task.save()

        class Parent:
            def get_success_url(self):
                return "/success/"

        class View(views.EnsurePreparationStartedMixin, Parent):
            object = mgmt_data.study_1
            request = type("Request", (), {"user": mgmt_roles.team})

        assert View().get_success_url() == "/success/"
        task.refresh_from_db()
        assert task.status == constants.TaskStatus.STARTED
        assert task.owner == mgmt_roles.team

    def test_extraction_started(self, mgmt_data, mgmt_roles):
        class Parent:
            def get_success_url(self):
                return "/success/"

        class View(views.EnsureExtractionStartedMixin, Parent):
            object = mgmt_data.tasks.prep_2  # any object with a study
            request = type("Request", (), {"user": mgmt_roles.team})

        assert View().get_success_url() == "/success/"
        # preparation is stopped and extraction is started
        assert Task.objects.get(pk=mgmt_data.tasks.prep_2.pk).status == (
            constants.TaskStatus.COMPLETED
        )
        extraction = Task.objects.get(pk=mgmt_data.tasks.extraction_2.pk)
        assert extraction.status == constants.TaskStatus.STARTED
        assert extraction.owner == mgmt_roles.team


@pytest.mark.django_db
class TestUserTaskList:
    def test_login_required(self, make_client):
        resp = make_client().get(reverse("mgmt:user-task-list"), follow=True)
        assertTemplateUsed(resp, "registration/login.html")

    def test_tasks(self, mgmt_data, mgmt_roles, make_client):
        resp = make_client(mgmt_roles.owner).get(reverse("mgmt:user-task-list"))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "mgmt/user_task_list.html")
        # only active tasks owned by the user
        assert set(resp.context["object_list"]) == {
            mgmt_data.tasks.extraction_1,
            mgmt_data.tasks.prep_2,
        }
        (item,) = resp.context["assessments"]
        assert item == {"assessment": mgmt_data.assessment, "num_tasks": 2, "num_robs": 0}
        assert mgmt_data.assessment.get_absolute_url() in resp.content.decode()

    def test_completed_tasks_excluded(self, mgmt_data, mgmt_roles, make_client):
        mgmt_data.tasks.extraction_1.stop_if_started()
        resp = make_client(mgmt_roles.owner).get(reverse("mgmt:user-task-list"))
        assert set(resp.context["object_list"]) == {mgmt_data.tasks.prep_2}

    def test_no_tasks(self, mgmt_data, mgmt_roles, make_client):
        resp = make_client(mgmt_roles.admin).get(reverse("mgmt:user-task-list"))
        assert list(resp.context["object_list"]) == []
        assert resp.context["assessments"] == []
        assert "No assigned tasks" in resp.content.decode()

    def test_includes_incomplete_reviews(
        self, mgmt_data, mgmt_roles, incomplete_review, make_client
    ):
        resp = make_client(mgmt_roles.team).get(reverse("mgmt:user-task-list"))
        (item,) = resp.context["assessments"]
        assert item == {"assessment": mgmt_data.assessment, "num_tasks": 0, "num_robs": 1}
        assert reverse("riskofbias:rob_assignments", args=(mgmt_data.assessment.id,)) in (
            resp.content.decode()
        )

    def test_assessments_ordered_by_year(self, mgmt_data, mgmt_roles, make_client):
        old = baker.make("assessment.Assessment", year=1990)
        study = baker.make("study.Study", assessment=old)
        task = Task.objects.get(study=study, type=constants.TaskType.PREPARATION)
        task.start_if_unstarted(mgmt_roles.owner)
        mgmt_data.assessment.year = 2030
        mgmt_data.assessment.save()
        resp = make_client(mgmt_roles.owner).get(reverse("mgmt:user-task-list"))
        assert [a["assessment"] for a in resp.context["assessments"]] == [mgmt_data.assessment, old]


@pytest.mark.django_db
class TestAssessmentTaskDashboard:
    def test_dashboard(self, mgmt_data, mgmt_roles, make_client):
        url = reverse("mgmt:task-dashboard", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "mgmt/assessment_dashboard.html")
        assert resp.context["breadcrumbs"][2].name == "Management dashboard"
        assert resp.context["all_tasks_plot"].layout.title.text is None
        assert [p.layout.title.text for p in resp.context["type_plots"]] == [
            "Preparation",
            "Data Extraction",
            "QA/QC",
            "Study Evaluation",
        ]
        # one plot per user with assigned tasks
        (user_plot,) = resp.context["user_plots"]
        assert user_plot.layout.title.text == "Task Owner"

    def test_config(self, mgmt_data, mgmt_roles, make_client):
        url = reverse("mgmt:task-dashboard", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team).get(url)
        assert resp.context["config"] == {
            "app": "mgmtStartup",
            "page": "Dashboard",
            "data": {"assessment_id": mgmt_data.assessment.id},
        }

    def test_only_this_assessment(self, mgmt_data, mgmt_roles, make_client):
        other = baker.make("assessment.Assessment")
        baker.make("study.Study", assessment=other)
        url = reverse("mgmt:task-dashboard", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team).get(url)
        assert resp.context["object_list"].count() == 8


@pytest.mark.django_db
class TestAssessmentTaskList:
    def test_list(self, mgmt_data, mgmt_roles, make_client):
        url = reverse("mgmt:task-list", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "mgmt/assessment_details.html")
        assert len(resp.context["object_list"]) == 8
        assert resp.context["breadcrumbs"][2].name == "Management dashboard"
        assert resp.context["breadcrumbs"][3].name == "Assignments"
        content = resp.content.decode()
        assert "Foo et al. 2020" in content
        assert "Bar et al. 2021" in content

    def test_filtered(self, mgmt_data, mgmt_roles, make_client):
        url = reverse("mgmt:task-list", args=(mgmt_data.assessment.id,))
        client = make_client(mgmt_roles.team)
        resp = client.get(url, {"study_name": "foo"})
        assert {t.study for t in resp.context["object_list"]} == {mgmt_data.study_1}
        resp = client.get(url, {"owner": mgmt_data.owner.id, "status": 990})
        assert set(resp.context["object_list"]) == {
            mgmt_data.tasks.extraction_1,
            mgmt_data.tasks.prep_2,
        }

    def test_only_this_assessment(self, mgmt_data, mgmt_roles, make_client):
        other = baker.make("assessment.Assessment")
        baker.make("study.Study", assessment=other)
        url = reverse("mgmt:task-list", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team).get(url)
        assert all(
            t.study.assessment_id == mgmt_data.assessment.id for t in resp.context["object_list"]
        )
        assert len(resp.context["object_list"]) == 8


@pytest.mark.django_db
class TestAssessmentAnalytics:
    def test_index(self, mgmt_data, mgmt_roles, make_client):
        url = reverse("mgmt:assessment-analytics", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "mgmt/analytics.html")
        assert [b.name for b in resp.context["breadcrumbs"][-2:]] == [
            "Management dashboard",
            "Analytics",
        ]

    @pytest.mark.parametrize(
        ("action", "template"),
        [
            ("time_series", "mgmt/analytics/time_series.html"),
            ("time_spent", "mgmt/analytics/time_spent.html"),
            ("overview", "mgmt/analytics/overview.html"),
        ],
    )
    def test_fragments(self, mgmt_data, mgmt_roles, make_client, action, template):
        url = reverse("mgmt:assessment-analytics", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team, htmx=True).get(url, {"action": action})
        assert resp.status_code == 200
        assertTemplateUsed(resp, template)
        assertTemplateNotUsed(resp, "mgmt/analytics.html")

    @pytest.mark.parametrize("action", ["", "unknown", "update"])
    def test_unknown_action_is_index(self, mgmt_data, mgmt_roles, make_client, action):
        url = reverse("mgmt:assessment-analytics", args=(mgmt_data.assessment.id,))
        resp = make_client(mgmt_roles.team).get(url, {"action": action})
        assertTemplateUsed(resp, "mgmt/analytics.html")

    def test_fragments_are_cached(self, mgmt_data, mgmt_roles, make_client):
        url = reverse("mgmt:assessment-analytics", args=(mgmt_data.assessment.id,))
        client = make_client(mgmt_roles.team, htmx=True)
        first = client.get(url, {"action": "overview"}).context["n"]
        baker.make("lit.Search", assessment=mgmt_data.assessment, source=1)
        assert client.get(url, {"action": "overview"}).context["n"] == first
