import pandas as pd

from hawc.apps.common.exports import clean_html


def test_clean_html():
    series = pd.Series(["<p>10 &lt; 20 &amp; 30&nbsp;&gt; 5</p>", "a<br>b", None])
    assert clean_html(series).tolist()[:2] == ["10 < 20 & 30 > 5", "a\nb"]
    assert pd.isna(clean_html(series).iloc[2])
