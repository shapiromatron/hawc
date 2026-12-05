import pytest

from hawc.apps.eco import exports, models


@pytest.mark.django_db
class TestEcoFlatComplete:
    def test_build_export(self, eco_data):
        qs = models.Result.objects.all().complete()
        export = exports.EcoFlatComplete(qs, filename="eco-test").build_export()
        assert export.filename == "eco-test"
        assert len(export.df) == 1
        row = export.df.iloc[0]
        assert row["result-name"] == "Result 1"
        assert row["cause-name"] == "Cause 1"
        assert row["effect-name"] == "Effect 1"
