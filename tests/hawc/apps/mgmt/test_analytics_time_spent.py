import pandas as pd
import pytest
from django.contrib.contenttypes.models import ContentType
from model_bakery import baker
from plotly.graph_objs._figure import Figure

from hawc.apps.mgmt.analytics import time_spent


@pytest.fixture
def spent(mgmt_data):
    """Time spent editing studies and tasks in the assessment, and in another assessment."""
    study_ct = ContentType.objects.get_for_model(mgmt_data.study_1)
    task_ct = ContentType.objects.get_for_model(mgmt_data.tasks.qa_1)

    def make(content_type, obj, seconds, assessment=mgmt_data.assessment):
        return baker.make(
            "assessment.TimeSpentEditing",
            assessment=assessment,
            content_type=content_type,
            object_id=obj.id,
            seconds=seconds,
        )

    make(study_ct, mgmt_data.study_1, 60)
    make(study_ct, mgmt_data.study_2, 180)
    make(task_ct, mgmt_data.tasks.qa_1, 30)
    make(task_ct, mgmt_data.tasks.qa_2, 0)  # no time spent; ignored
    other = baker.make("assessment.Assessment")
    make(study_ct, mgmt_data.study_1, 999, assessment=other)
    return mgmt_data


@pytest.mark.django_db
class TestTimeSpentDf:
    def test_df(self, spent):
        df = time_spent.time_spent_df(spent.assessment.id)
        assert list(df.columns) == ["app", "model", "id", "seconds"]
        assert df["seconds"].tolist() == [30, 60, 180]
        # sorted by app, model and id
        assert df["model"].tolist() == ["mgmt.task", "study.study", "study.study"]
        assert df["app"].tolist() == ["mgmt", "study", "study"]
        study_ids = df.loc[df["model"] == "study.study", "id"].tolist()
        assert study_ids == sorted(study_ids)

    def test_empty(self, mgmt_data):
        df = time_spent.time_spent_df(mgmt_data.assessment.id)
        assert df.empty
        assert list(df.columns) == ["app", "model", "id", "seconds"]


@pytest.mark.django_db
class TestTimeSpentPlot:
    def test_plot(self, spent):
        df = time_spent.time_spent_df(spent.assessment.id)
        fig = time_spent.time_spent_per_model_plot(df)
        assert isinstance(fig, Figure)
        assert {trace.name for trace in fig.data} == {""}
        assert fig.layout.xaxis.type == "log"
        assert list(fig.layout.xaxis.tickvals) == [10, 100, 1000]

    def test_empty(self, mgmt_data):
        df = time_spent.time_spent_df(mgmt_data.assessment.id)
        fig = time_spent.time_spent_per_model_plot(df)
        assert isinstance(fig, Figure)


class TestTotalTimeSpent:
    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (0, "0.0 hours"),
            (3600, "1.0 hours"),
            (39 * 3600, "39.0 hours"),
            (40 * 3600, "5.0 work days"),  # 8 hour work days
            (199 * 3600, "24.9 work days"),
            (200 * 3600, "5.0 work weeks"),  # 5 day work weeks
            (400 * 3600, "10.0 work weeks"),
        ],
    )
    def test_total(self, seconds, expected):
        df = pd.DataFrame({"seconds": [seconds / 2, seconds / 2]})
        assert time_spent.total_time_spent(df) == expected


@pytest.mark.django_db
class TestTimeSpentSummary:
    def test_summary(self, spent):
        df = time_spent.time_spent_df(spent.assessment.id)
        summary = time_spent.time_spent_summary_df(df)
        assert list(summary.columns) == [
            "model",
            "N",
            "Total (hours)",
            "Mean (seconds)",
            "SD (seconds)",
            "Minimum (seconds)",
            "5th (seconds)",
            "25th (seconds)",
            "50th (seconds)",
            "75th (seconds)",
            "95th (seconds)",
            "Maximum (seconds)",
        ]
        rows = {row["model"]: row for row in summary.to_dict("records")}
        study = rows["study.study"]
        assert study["N"] == 2
        assert study["Total (hours)"] == pytest.approx(240 / 3600)
        assert study["Mean (seconds)"] == pytest.approx(120)
        assert study["Minimum (seconds)"] == 60
        assert study["Maximum (seconds)"] == 180
        task = rows["mgmt.task"]
        assert task["N"] == 1
        assert task["SD (seconds)"] == "-"  # standard deviation is undefined for one value

    def test_empty(self):
        df = pd.DataFrame(columns=["app", "model", "id", "seconds"])
        summary = time_spent.time_spent_summary_df(df)
        assert summary.empty
        assert list(summary.columns)[:3] == ["model", "N", "Total (hours)"]
        # an empty summary can still be rendered
        assert "<table" in summary.to_html()


@pytest.mark.django_db
class TestGetContextData:
    def test_context(self, spent):
        context = time_spent.get_context_data(spent.assessment)
        assert context["assessment"] == spent.assessment
        assert context["assessment_pk"] == spent.assessment.id
        assert context["total_time_spent"] == "0.1 hours"
        assert isinstance(context["time_spent_per_model_plot"], Figure)
        assert "study.study" in context["time_spent_tbl"]
        assert "table table-striped" in context["time_spent_tbl"]

    def test_empty(self, mgmt_data):
        context = time_spent.get_context_data(mgmt_data.assessment)
        assert context["total_time_spent"] == "0.0 hours"
        assert "<table" in context["time_spent_tbl"]
