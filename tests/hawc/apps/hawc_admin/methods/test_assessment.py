import pandas as pd
import pytest
from pandas.io.formats.style import Styler
from plotly.graph_objs import Figure

from hawc.apps.hawc_admin.methods import assessment
from hawc.apps.hawc_admin.methods.assessment import AssessmentGrowthSettings, growth_matrix, size_df


@pytest.mark.django_db
def test_growth_matrix():
    df = assessment.growth_matrix(days=3650)
    assert isinstance(df, Styler)
    assert isinstance(df.data, pd.DataFrame)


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
