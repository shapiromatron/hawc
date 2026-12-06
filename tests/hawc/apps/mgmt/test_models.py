from datetime import timedelta

import pytest
from django.utils import timezone
from model_bakery import baker
from plotly.graph_objs._figure import Figure

from hawc.apps.mgmt import constants
from hawc.apps.mgmt.models import Task


@pytest.mark.django_db
class TestTask:
    def test_str(self, mgmt_data):
        assert str(mgmt_data.tasks.extraction_1) == "Foo et al. 2020: Data Extraction"
        assert str(mgmt_data.tasks.rob_2) == "Bar et al. 2021: Study Evaluation"

    def test_get_assessment(self, mgmt_data):
        assert mgmt_data.tasks.prep_1.get_assessment() == mgmt_data.assessment

    def test_get_json_has_no_serializer(self, mgmt_data):
        # no serializer is registered for tasks
        with pytest.raises(ValueError, match="Serializer not found"):
            mgmt_data.tasks.prep_1.get_json()

    def test_meta(self, mgmt_data):
        assert Task._meta.unique_together == (("study", "type"),)
        # ordered by study (alphabetically by citation) and then task type
        tasks = list(Task.objects.filter(study__assessment=mgmt_data.assessment))
        assert [(t.study.short_citation, t.type) for t in tasks] == sorted(
            (t.study.short_citation, t.type) for t in tasks
        )
        assert tasks[0].study == mgmt_data.study_2

    def test_initial_state(self, mgmt_data):
        task = mgmt_data.tasks.qa_1
        assert task.status == constants.TaskStatus.NOT_STARTED
        assert task.owner is None
        assert (task.open, task.started, task.completed) == (False, None, None)

    def test_save_not_started(self, mgmt_data):
        task = mgmt_data.tasks.extraction_1
        assert task.started is not None
        task.status = constants.TaskStatus.NOT_STARTED
        task.save()
        task.refresh_from_db()
        assert (task.open, task.started, task.completed) == (False, None, None)

    def test_save_started(self, mgmt_data):
        task = mgmt_data.tasks.qa_1
        task.status = constants.TaskStatus.STARTED
        task.save()
        task.refresh_from_db()
        assert task.open is True
        assert task.started is not None
        assert task.completed is None

    @pytest.mark.parametrize(
        "status", [constants.TaskStatus.COMPLETED, constants.TaskStatus.ABANDONED]
    )
    def test_save_closed(self, mgmt_data, status):
        task = mgmt_data.tasks.extraction_1
        assert task.open is True
        task.status = status
        task.save()
        task.refresh_from_db()
        assert task.open is False
        assert task.completed is not None

    def test_save_restarting_clears_completed(self, mgmt_data):
        task = mgmt_data.tasks.prep_1
        assert task.completed is not None
        task.status = constants.TaskStatus.STARTED
        task.save()
        task.refresh_from_db()
        assert task.completed is None
        assert task.open is True

    def test_start_if_unstarted(self, mgmt_data):
        task = mgmt_data.tasks.qa_1
        task.start_if_unstarted(mgmt_data.owner)
        task.refresh_from_db()
        assert task.status == constants.TaskStatus.STARTED
        assert task.owner == mgmt_data.owner
        assert task.open is True

    @pytest.mark.parametrize(
        "attr", ["extraction_1", "prep_1", "rob_2"]
    )  # started, completed, abandoned
    def test_start_if_unstarted_noop(self, mgmt_data, attr):
        task = getattr(mgmt_data.tasks, attr)
        status, owner = task.status, task.owner
        task.start_if_unstarted(baker.make("myuser.HAWCUser"))
        task.refresh_from_db()
        assert (task.status, task.owner) == (status, owner)

    def test_stop_if_started(self, mgmt_data):
        task = mgmt_data.tasks.extraction_1
        task.stop_if_started()
        task.refresh_from_db()
        assert task.status == constants.TaskStatus.COMPLETED
        assert task.open is False
        assert task.completed is not None

    @pytest.mark.parametrize(
        "attr", ["qa_1", "prep_1", "rob_2"]
    )  # not started, completed, abandoned
    def test_stop_if_started_noop(self, mgmt_data, attr):
        task = getattr(mgmt_data.tasks, attr)
        status = task.status
        task.stop_if_started()
        task.refresh_from_db()
        assert task.status == status

    @pytest.mark.parametrize(
        ("status", "days", "expected"),
        [
            (constants.TaskStatus.NOT_STARTED, -1, True),
            (constants.TaskStatus.STARTED, -1, True),
            (constants.TaskStatus.STARTED, 1, False),
            (constants.TaskStatus.COMPLETED, -1, False),
            (constants.TaskStatus.ABANDONED, -1, False),
            (constants.TaskStatus.STARTED, None, False),  # no due date
        ],
    )
    def test_overdue(self, status, days, expected):
        due_date = None if days is None else timezone.now() + timedelta(days=days)
        task = Task(status=status, due_date=due_date)
        assert bool(task.overdue) is expected

    def test_barchart_counts(self, mgmt_data):
        tasks = list(Task.objects.filter(study__assessment=mgmt_data.assessment))
        figure = Task.barchart(tasks, title="All tasks")
        assert isinstance(figure, Figure)
        assert figure.layout.title.text == "All tasks"
        # one trace per status, with a count for each
        counts = {trace.y[0]: trace.x[0] for trace in figure.data}
        assert counts == {"Not Started": 4, "Started": 2, "Completed": 1, "Abandoned": 1}

    def test_barchart_empty(self):
        figure = Task.barchart([])
        assert {trace.x[0] for trace in figure.data} == {0}
        assert len(figure.data) == len(constants.TaskStatus.choices)

    def test_barchart_accepts_iterables(self, mgmt_data):
        tasks = Task.objects.filter(study=mgmt_data.study_1)
        figure = Task.barchart(filter(lambda t: t.type == constants.TaskType.QA, tasks))
        counts = {trace.y[0]: trace.x[0] for trace in figure.data}
        assert counts["Not Started"] == 1
