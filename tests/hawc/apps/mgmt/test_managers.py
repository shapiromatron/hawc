import pytest
from model_bakery import baker

from hawc.apps.mgmt import constants, managers
from hawc.apps.mgmt.models import Task

TYPES = constants.TaskType


def _types(study) -> set[int]:
    return set(Task.objects.filter(study=study).values_list("type", flat=True))


@pytest.mark.django_db
class TestTaskQuerySet:
    def test_queryset_type(self):
        assert isinstance(Task.objects.all(), managers.TaskQuerySet)

    def test_owned_by(self, mgmt_data):
        qs = Task.objects.all().owned_by(mgmt_data.owner)
        assert set(qs) == {mgmt_data.tasks.extraction_1, mgmt_data.tasks.prep_2}
        assert Task.objects.all().owned_by(baker.make("myuser.HAWCUser")).count() == 0

    def test_exclude_completed_and_abandoned(self, mgmt_data):
        qs = Task.objects.filter(study__assessment=mgmt_data.assessment)
        remaining = set(qs.exclude_completed_and_abandonded())
        assert mgmt_data.tasks.prep_1 not in remaining  # completed
        assert mgmt_data.tasks.rob_2 not in remaining  # abandoned
        assert len(remaining) == 6


@pytest.mark.django_db
class TestTaskManager:
    def test_get_qs(self, mgmt_data):
        other = baker.make("assessment.Assessment")
        assert Task.objects.get_qs(mgmt_data.assessment.id).count() == 8
        assert Task.objects.get_qs(other.id).count() == 0

    def test_study_signal_creates_tasks(self, mgmt_data):
        assert _types(mgmt_data.study_1) == set(TYPES.values)

    @pytest.mark.parametrize(
        ("kwargs", "expected"),
        [
            ({}, {TYPES.PREPARATION, TYPES.EXTRACTION, TYPES.QA, TYPES.ROB}),
            ({"enable_data_extraction": False}, {TYPES.PREPARATION, TYPES.ROB}),
            ({"enable_risk_of_bias": False}, {TYPES.PREPARATION, TYPES.EXTRACTION, TYPES.QA}),
            ({"enable_data_extraction": False, "enable_risk_of_bias": False}, {TYPES.PREPARATION}),
            ({"enable_project_management": False}, set()),
        ],
    )
    def test_tasks_depend_on_assessment_settings(self, kwargs, expected):
        assessment = baker.make("assessment.Assessment", **kwargs)
        study = baker.make("study.Study", assessment=assessment)
        assert _types(study) == expected

    def test_create_study_tasks_only_adds_missing(self, mgmt_data):
        mgmt_data.tasks.extraction_1.delete()
        Task.objects.create_study_tasks(mgmt_data.study_1)
        assert _types(mgmt_data.study_1) == set(TYPES.values)
        # existing tasks are unchanged
        prep = Task.objects.get(pk=mgmt_data.tasks.prep_1.pk)
        assert prep.status == constants.TaskStatus.COMPLETED
        # and nothing is duplicated
        Task.objects.create_study_tasks(mgmt_data.study_1)
        assert Task.objects.filter(study=mgmt_data.study_1).count() == 4

    def test_create_assessment_tasks(self, mgmt_data):
        Task.objects.filter(study__assessment=mgmt_data.assessment).delete()
        Task.objects.create_assessment_tasks(mgmt_data.assessment)
        assert _types(mgmt_data.study_1) == set(TYPES.values)
        assert _types(mgmt_data.study_2) == set(TYPES.values)

    def test_create_assessment_tasks_disabled(self, mgmt_data):
        Task.objects.filter(study__assessment=mgmt_data.assessment).delete()
        mgmt_data.assessment.enable_project_management = False
        Task.objects.create_assessment_tasks(mgmt_data.assessment)
        assert Task.objects.filter(study__assessment=mgmt_data.assessment).count() == 0

    def test_assessment_signal_creates_tasks(self, mgmt_data):
        # tasks are added when an assessment is saved
        Task.objects.filter(study__assessment=mgmt_data.assessment).delete()
        mgmt_data.assessment.save()
        assert Task.objects.filter(study__assessment=mgmt_data.assessment).count() == 8

    def test_ensure_preparation_started(self, mgmt_data):
        task = mgmt_data.tasks.prep_1
        task.status = constants.TaskStatus.NOT_STARTED
        task.save()
        Task.objects.ensure_preparation_started(mgmt_data.study_1, mgmt_data.owner)
        task.refresh_from_db()
        assert task.status == constants.TaskStatus.STARTED
        assert task.owner == mgmt_data.owner

    def test_ensure_preparation_stopped(self, mgmt_data):
        Task.objects.ensure_preparation_stopped(mgmt_data.study_2)
        task = Task.objects.get(pk=mgmt_data.tasks.prep_2.pk)
        assert task.status == constants.TaskStatus.COMPLETED

    def test_ensure_extraction_started(self, mgmt_data):
        Task.objects.ensure_extraction_started(mgmt_data.study_2, mgmt_data.owner)
        task = Task.objects.get(pk=mgmt_data.tasks.extraction_2.pk)
        assert task.status == constants.TaskStatus.STARTED
        assert task.owner == mgmt_data.owner

    def test_ensure_rob_started(self, mgmt_data):
        Task.objects.ensure_rob_started(mgmt_data.study_1, mgmt_data.owner)
        task = Task.objects.get(pk=mgmt_data.tasks.rob_1.pk)
        assert task.status == constants.TaskStatus.STARTED
        assert task.owner == mgmt_data.owner

    def test_ensure_rob_stopped(self, mgmt_data):
        task = mgmt_data.tasks.rob_1
        task.status = constants.TaskStatus.STARTED
        task.save()
        Task.objects.ensure_rob_stopped(mgmt_data.study_1)
        task.refresh_from_db()
        assert task.status == constants.TaskStatus.COMPLETED

    @pytest.mark.parametrize(
        "method", ["ensure_preparation_started", "ensure_extraction_started", "ensure_rob_started"]
    )
    def test_ensure_started_without_task(self, mgmt_data, method):
        # studies without tasks are ignored
        Task.objects.filter(study=mgmt_data.study_1).delete()
        getattr(Task.objects, method)(mgmt_data.study_1, mgmt_data.owner)
        assert Task.objects.filter(study=mgmt_data.study_1).count() == 0

    @pytest.mark.parametrize("method", ["ensure_preparation_stopped", "ensure_rob_stopped"])
    def test_ensure_stopped_without_task(self, mgmt_data, method):
        Task.objects.filter(study=mgmt_data.study_1).delete()
        getattr(Task.objects, method)(mgmt_data.study_1)
        assert Task.objects.filter(study=mgmt_data.study_1).count() == 0
