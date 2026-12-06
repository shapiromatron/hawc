import pandas as pd
import pytest
from model_bakery import baker
from plotly.graph_objs._figure import Figure

from hawc.apps.assessment import constants as assessment_constants
from hawc.apps.lit.models import Reference
from hawc.apps.mgmt.analytics import time_series
from hawc.apps.riskofbias.models import RiskOfBias
from hawc.apps.study.models import Study

from ..epi.data import build_epi_data
from ..epiv2.data import build_epiv2_data


@pytest.fixture
def series(mgmt_data):
    """Add content created over time to the assessment."""
    assessment = mgmt_data.assessment
    baker.make("lit.Reference", assessment=assessment, _quantity=3)
    # studies also create references
    assert Reference.objects.filter(assessment=assessment).count() == 5
    baker.make("summary.Visual", assessment=assessment, visual_type=0, _quantity=2)
    return mgmt_data


@pytest.mark.django_db
class TestGetData:
    def test_get_data(self, series):
        df = time_series.get_data(Reference, "month", series.assessment.id)
        assert list(df.columns) == ["date", "n"]
        assert df["n"].tolist() == [5]
        assert pd.api.types.is_datetime64_any_dtype(df["date"])

    def test_filter_str(self, series):
        df = time_series.get_data(Study, "month", series.assessment.id)
        assert df["n"].tolist() == [2]

    def test_related_filter(self, mgmt_data):
        baker.make("riskofbias.RiskOfBias", study=mgmt_data.study_1)
        baker.make("riskofbias.RiskOfBias", study=mgmt_data.study_2)
        df = time_series.get_data(
            RiskOfBias, "month", mgmt_data.assessment.id, "study__assessment_id"
        )
        assert df["n"].tolist() == [2]

    def test_empty(self, mgmt_data):
        Reference.objects.filter(assessment=mgmt_data.assessment).delete()
        df = time_series.get_data(Reference, "month", mgmt_data.assessment.id)
        assert df.empty
        assert list(df.columns) == ["date", "n"]


class TestTimeSeries:
    def test_cumulative(self):
        df = pd.DataFrame(
            {"date": pd.to_datetime(["2020-01-01", "2020-02-01", "2020-03-01"]), "n": [1, 2, 3]}
        )
        fig = time_series.time_series(df)
        assert isinstance(fig, Figure)
        assert list(fig.data[0].y) == [1, 3, 6]

    def test_empty(self):
        fig = time_series.time_series(pd.DataFrame(columns=["date", "n"]))
        assert fig.layout.annotations[0].text == "No Data Available"


class TestBuildTimeDf:
    def test_table(self):
        df = pd.DataFrame({"date": pd.to_datetime(["2020-01-01", "2020-03-01"]), "n": [2, 3]})
        table = time_series.build_time_df(df)
        assert table.columns.tolist() == ["Month", "# items"]
        assert table["Month"].tolist() == ["January 2020", "March 2020"]
        assert table["# items"].tolist() == [2, 5]

    def test_empty(self):
        assert time_series.build_time_df(pd.DataFrame(columns=["date", "n"])) is None


class TestBuildTimeSeries:
    def test_with_data(self):
        df = pd.DataFrame({"date": pd.to_datetime(["2020-01-01"]), "n": [4]})
        result = time_series.build_time_series("refs", df)
        assert result.key == "refs"
        assert isinstance(result.figure, Figure)
        assert "January 2020" in result.table_html

    def test_empty(self):
        result = time_series.build_time_series("refs", pd.DataFrame(columns=["date", "n"]))
        assert result.key == "refs"
        assert result.table_html == ""
        assert result.figure.layout.annotations[0].text == "No Data Available"


@pytest.mark.django_db
class TestGetContextData:
    def test_common(self, series):
        context = time_series.get_context_data(series.assessment)
        assert context["assessment"] == series.assessment
        assert context["assessment_pk"] == series.assessment.id
        assert context["rob_title"].endswith("created over time")
        assert {"refs", "studies", "robs", "experiments", "endpoints", "visuals"} <= set(context)
        assert context["refs"].key == "ref"
        assert "<td>5</td>" in context["refs"].table_html
        assert context["studies"].key == "study"
        assert "<td>2</td>" in context["studies"].table_html
        assert "<td>2</td>" in context["visuals"].table_html
        # nothing has been created for these
        assert context["robs"].table_html == ""
        assert context["experiments"].table_html == ""
        assert context["endpoints"].table_html == ""

    def test_epi_version_1(self, series):
        series.assessment.epi_version = assessment_constants.EpiVersion.V1
        series.assessment.save()
        build_epi_data(series.assessment)
        context = time_series.get_context_data(series.assessment)
        assert context["sp"].key == "sp"
        assert context["outcome"].key == "outcomes"
        assert context["sp"].table_html != ""
        assert context["outcome"].table_html != ""

    def test_epi_version_2(self, series):
        series.assessment.epi_version = assessment_constants.EpiVersion.V2
        series.assessment.save()
        build_epiv2_data(series.assessment)
        context = time_series.get_context_data(series.assessment)
        assert context["sp"].key == "sp"
        assert context["outcome"].key == "outcomes"
        assert context["sp"].table_html != ""
        assert context["outcome"].table_html != ""

    def test_epi_versions_are_exclusive(self, series):
        # data for the other epidemiology version isn't included
        series.assessment.epi_version = assessment_constants.EpiVersion.V2
        series.assessment.save()
        build_epi_data(series.assessment)
        context = time_series.get_context_data(series.assessment)
        assert context["sp"].table_html == ""
        assert context["outcome"].table_html == ""

    def test_no_epi_version(self, series):
        # unrecognized epidemiology versions don't include epidemiology data
        series.assessment.epi_version = 99
        context = time_series.get_context_data(series.assessment)
        assert "sp" not in context
        assert "outcome" not in context
