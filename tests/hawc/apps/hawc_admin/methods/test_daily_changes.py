import pandas as pd
import pytest
from pandas.io.formats.style import Styler
from plotly.graph_objs import Figure

from hawc.apps.hawc_admin.methods import daily_changes
from hawc.apps.hawc_admin.methods.daily_changes import _get_df

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@pytest.mark.django_db
class TestDailyChanges:
    def test_outputs(self, make_revisions):
        make_revisions(30)
        data = daily_changes()
        assert set(data) == {"lines", "lines_data", "boxplot", "boxplot_data", "punchcard"}
        assert isinstance(data["lines"], Figure)
        assert data["lines"].layout.title.text == "changes per day"
        assert isinstance(data["boxplot"], Figure)
        assert data["boxplot"].layout.title.text == "changes per day of week"

    def test_summaries(self, make_revisions):
        make_revisions(30)
        data = daily_changes()
        # one revision per day
        assert data["lines_data"].loc["count", "n"] == 30
        assert data["lines_data"].loc["max", "n"] == 1
        assert set(data["boxplot_data"].columns) == set(WEEKDAYS)

    def test_punchcard(self, make_revisions):
        make_revisions(30)
        styler = daily_changes()["punchcard"]()
        assert isinstance(styler, Styler)
        # all days of the week, in order
        assert list(styler.data.index) == WEEKDAYS
        assert styler.data.to_numpy().sum() == 30

    def test_multiple_per_day(self, make_revisions):
        make_revisions(10)
        make_revisions(5)
        data = daily_changes()
        assert data["lines_data"].loc["max", "n"] == 2

    def test_old_revisions_ignored(self, make_revisions):
        make_revisions(3)
        make_revisions(400)
        data = daily_changes()
        # only the last year is included; today is included when it's the same utc day
        assert data["lines_data"].loc["count", "n"] <= 366


@pytest.mark.django_db
class TestGetDf:
    def test_get_df(self, make_revisions):
        from reversion.models import Revision

        make_revisions(3)
        df = _get_df(Revision, "day", "date_created")
        assert isinstance(df, pd.DataFrame)
        assert list(df.columns) == ["date", "n"]
        assert len(df) == 3
        assert df.n.tolist() == [1, 1, 1]
