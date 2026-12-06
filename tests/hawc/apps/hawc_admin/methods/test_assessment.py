import pandas as pd
import pytest
from django.http import Http404
from model_bakery import baker
from pandas.io.formats.style import Styler
from plotly.graph_objs import Figure

from hawc.apps.hawc_admin.methods import assessment
from hawc.apps.hawc_admin.methods.assessment import AssessmentGrowthSettings, growth_matrix, size_df


@pytest.mark.django_db
class TestGrowthMatrix:
    def test_matrix(self, admin_data):
        styler = growth_matrix(days=30)
        assert isinstance(styler, Styler)
        df = styler.data
        assert list(df.columns) == ["Reference", "Study", "RiskOfBias", "Endpoint", "Visual"]
        assert list(df.index) == [f"{admin_data.assessment.name} [{admin_data.assessment.id}]"]
        row = df.iloc[0]
        # the study is also a reference
        assert row["Reference"] == 2
        assert row["Study"] == 1
        assert row["RiskOfBias"] == 1
        assert row["Endpoint"] == 5
        assert row["Visual"] == 1

    def test_ordered_by_effort(self, admin_data):
        # assessments with more (weighted) items are listed first
        baker.make("summary.Visual", assessment=baker.make("assessment.Assessment"), settings={})
        busy = admin_data.assessment
        df = growth_matrix(days=30).data
        assert df.index[0].endswith(f"[{busy.id}]")
        assert len(df) == 2

    def test_empty(self, db):
        # all item types are required
        with pytest.raises(ValueError):
            growth_matrix()

    def test_days(self, admin_data):
        with pytest.raises(ValueError):
            growth_matrix(days=-1)

    def test_get_data(self, admin_data):
        df = assessment._get_data(assessment.Visual, days=30)
        assert df.to_dict(orient="records") == [
            {"assess_id": admin_data.assessment.id, "n": 1, "field": "Visual"}
        ]


@pytest.mark.django_db
class TestAssessmentGrowthSettings:
    def form(self, admin_data, **kw):
        data = {"assessment_id": admin_data.assessment.id, "grouper": "YE", "log": True}
        data.update(kw)
        form = AssessmentGrowthSettings(data=data)
        assert form.is_valid(), form.errors
        return form

    def test_time_series(self, admin_data):
        assessment_, fig = self.form(admin_data).time_series()
        assert assessment_ == admin_data.assessment
        assert isinstance(fig, Figure)
        assert {trace.name for trace in fig.data} == {
            "Reference",
            "Study",
            "RiskOfBias",
            "Endpoint",
            "Visual",
        }
        assert str(assessment_) in fig.layout.title.text
        assert fig.layout.yaxis.type == "log"

    @pytest.mark.parametrize("grouper", ["YE", "QE", "ME", "W", "D"])
    def test_groupers(self, admin_data, grouper):
        _, fig = self.form(admin_data, grouper=grouper).time_series()
        assert isinstance(fig, Figure)

    def test_linear(self, admin_data):
        data = {"assessment_id": admin_data.assessment.id, "grouper": "W"}
        form = AssessmentGrowthSettings(data=data)
        assert form.is_valid()
        _, fig = form.time_series()
        # log is false when not checked
        assert fig.layout.yaxis.type != "log"

    def test_defaults(self, admin_data):
        form = AssessmentGrowthSettings(data={"assessment_id": admin_data.assessment.id})
        assert form.is_valid()
        _, fig = form.time_series()
        assert isinstance(fig, Figure)

    def test_partial_data(self, db):
        # item types without data are skipped
        item = baker.make("assessment.Assessment")
        baker.make("summary.Visual", assessment=item, settings={})
        form = AssessmentGrowthSettings(data={"assessment_id": item.id})
        assert form.is_valid()
        _, fig = form.time_series()
        assert [trace.name for trace in fig.data] == ["Visual"]

    def test_no_data(self, db):
        item = baker.make("assessment.Assessment")
        form = AssessmentGrowthSettings(data={"assessment_id": item.id})
        assert form.is_valid()
        with pytest.raises(Http404):
            form.time_series()

    def test_assessment_not_found(self, db):
        form = AssessmentGrowthSettings(data={"assessment_id": 999999})
        assert form.is_valid()
        with pytest.raises(Http404):
            form.time_series()

    def test_invalid(self, db):
        assert not AssessmentGrowthSettings(data={}).is_valid()
        assert not AssessmentGrowthSettings(data={"assessment_id": 1, "grouper": "x"}).is_valid()


@pytest.mark.django_db
class TestSizeDf:
    def test_counts(self, admin_data):
        df = size_df()
        row = df[df["id"] == admin_data.assessment.id].iloc[0]
        assert row["num ani endpoints"] == 5
        assert row["num visuals"] == 1
        assert row["num references"] == 2
        assert row["num studies"] == 1
        assert row["num epi outcomes"] == 0
        assert row["num epi results"] == 0
        assert row["num invitro ivendpoints"] == 0

    def test_columns(self, admin_data):
        df = size_df()
        assert list(df.columns)[:4] == ["id", "name", "created", "last updated"]
        assert "num ani endpoints" in df.columns

    def test_formatting(self, admin_data):
        df = size_df()
        assessment_ = admin_data.assessment
        row = df[df["id"] == assessment_.id].iloc[0]
        # names are linked
        assert row["name"] == f"<a href='/assessment/{assessment_.id}/'>{assessment_.name}</a>"
        # dates are strings
        assert isinstance(row["created"], str)
        assert isinstance(row["last updated"], str)

    def test_sorted(self, admin_data):
        baker.make("assessment.Assessment")
        df = size_df()
        assert isinstance(df, pd.DataFrame)
        assert df["id"].is_monotonic_increasing
