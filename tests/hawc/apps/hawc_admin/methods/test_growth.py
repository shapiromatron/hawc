import pandas as pd
import pytest
from plotly.graph_objs import Figure

from hawc.apps.animal.models import Endpoint
from hawc.apps.assessment.models import Assessment
from hawc.apps.hawc_admin.methods import GrowthForm
from hawc.apps.hawc_admin.methods.constants import GrowthModels
from hawc.apps.lit.models import Reference
from hawc.apps.summary.models import Visual


def form(**data) -> GrowthForm:
    form = GrowthForm(data=data)
    assert form.is_valid(), form.errors
    return form


@pytest.mark.django_db
class TestGrowthForm:
    @pytest.mark.parametrize(
        ("model", "title"),
        [
            (GrowthModels.user, "Growth of new users"),
            (GrowthModels.assessment, "Growth of assessments"),
            (GrowthModels.reference, "Growth of references"),
            (GrowthModels.study, "Growth of studies"),
            (GrowthModels.endpoint, "Growth of endpoints"),
            (GrowthModels.visual, "Growth of visuals"),
        ],
    )
    def test_models(self, admin_data, model, title):
        df, fig = form(model=model, grouper="year").get_data()
        assert isinstance(df, pd.DataFrame)
        assert not df.empty
        assert isinstance(fig, Figure)
        assert fig.layout.title.text == title

    def test_counts(self, admin_data):
        # the fixture database has items as well
        df, _ = form(model=GrowthModels.endpoint, grouper="year").get_data()
        assert df.n.sum() == Endpoint.objects.count()
        df, _ = form(model=GrowthModels.visual, grouper="year").get_data()
        assert df.n.sum() == Visual.objects.count()

    @pytest.mark.parametrize("grouper", ["year", "quarter", "month", "week", "day"])
    def test_groupers(self, admin_data, grouper):
        df, _ = form(model=GrowthModels.reference, grouper=grouper).get_data()
        assert df.n.sum() == Reference.objects.count()

    def test_cumulative(self, admin_data):
        df, fig = form(model=GrowthModels.user, grouper="year", cumulative="on").get_data()
        # the figure is cumulative; data are not
        assert fig.layout.title.text == "Cumulative # of new users"
        assert fig.data[0].y[-1] == df.n.sum()

    def test_defaults(self, admin_data):
        # defaults to annual assessments
        df, fig = form().get_data()
        assert fig.layout.title.text == "Growth of assessments"
        assert df.n.sum() == Assessment.objects.count()

    def test_invalid(self):
        assert not GrowthForm(data={"model": "nope"}).is_valid()
        assert not GrowthForm(data={"grouper": "nope"}).is_valid()

    def test_unreachable_model(self, admin_data):
        growth_form = form()
        growth_form.cleaned_data["model"] = "nope"
        with pytest.raises(ValueError, match="Should not be reachable"):
            growth_form.get_data()

    def test_bar_or_line(self):
        growth_form = GrowthForm()
        small = pd.DataFrame({"date": pd.date_range("2020-01-01", periods=299), "n": 1})
        large = pd.DataFrame({"date": pd.date_range("2020-01-01", periods=300), "n": 1})
        assert growth_form._get_figure(small, False, "Items").data[0].type == "bar"
        assert growth_form._get_figure(large, False, "Items").data[0].type == "scatter"
