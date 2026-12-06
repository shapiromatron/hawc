import numpy as np
import pandas as pd
import pytest
from plotly.graph_objs._figure import Figure

from hawc.apps.mgmt.analytics import common


class TestPercentage:
    @pytest.mark.parametrize(
        ("numerator", "denominator", "expected"),
        [(1, 4, 0.25), (0, 5, 0), (3, 3.0, 1.0), (5, 0, 0), (0, 0, 0), (5, 0.0, 0)],
    )
    def test_percentage(self, numerator, denominator, expected):
        assert common.percentage(numerator, denominator) == expected


class TestUpdateXScale:
    def test_log_ticks(self):
        scale = common.update_xscale(1, 1000)
        assert scale["tickmode"] == "array"
        assert list(scale["tickvals"]) == [1, 10, 100, 1000]
        assert scale["ticktext"] == ["1", "10", "100", "1,000"]

    def test_fractional_range_rounds_outward(self):
        scale = common.update_xscale(3, 450)
        assert list(scale["tickvals"]) == [1, 10, 100, 1000]

    def test_single_value(self):
        scale = common.update_xscale(10, 10)
        assert list(scale["tickvals"]) == [10]

    @pytest.mark.parametrize(("low", "high"), [(np.nan, np.nan), (np.nan, 10), (pd.NA, pd.NA)])
    def test_missing_values_default_to_one(self, low, high):
        scale = common.update_xscale(low, high)
        assert scale["tickvals"][0] == 1


class TestEmptyPlot:
    def test_empty_plot(self):
        fig = common.empty_plot()
        assert isinstance(fig, Figure)
        (annotation,) = fig.layout.annotations
        assert annotation.text == "No Data Available"
        assert fig.layout.xaxis.title.text == ""
        assert fig.layout.yaxis.title.text == ""


class TestHtmlConfig:
    def test_to_html(self):
        df = pd.DataFrame({"a": [1.23456, 2.0], "b": ["x", "y"]})
        html = df.to_html(**common.pd_html_config)
        assert "table table-striped" in html
        assert "1.23" in html
        assert "1.23456" not in html
        assert "border=" not in html
        # index is not displayed
        assert "<th>0</th>" not in html
