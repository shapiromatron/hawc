import datetime

import pandas as pd
import pytest

from hawc.apps.epimeta import exports, models

from .data import build_epimeta_data


def _results(assessment):
    return models.MetaResult.objects.filter(protocol__study__assessment=assessment).order_by("id")


@pytest.mark.django_db
class TestEpiMetaExporter:
    def test_columns_and_values(self, meta_data):
        df = exports.EpiMetaExporter().get_df(_results(meta_data.assessment))
        assert len(df) == 2  # one row per single result
        row = df.sort_values("single_result-exposure_name").iloc[0]
        assert row["study-short_citation"] == "Foo et al. 2020"
        assert row["meta_protocol-name"] == "Protocol 1"
        assert row["meta_protocol-url"] == f"/epi-meta/protocol/{meta_data.protocol.id}/"
        assert row["meta_protocol-protocol_type"] == "Meta-analysis"
        assert row["meta_protocol-lit_search_strategy"] == "Systematic"
        assert row["meta_protocol-lit_search_start_date"] == "2000-01-01"
        assert row["meta_protocol-lit_search_end_date"] == "2020-01-01"
        assert row["meta_protocol-inclusion_criteria"] == "Included in humans"
        assert row["meta_protocol-exclusion_criteria"] == "Review article"
        assert row["meta_result-url"] == f"/epi-meta/result/{meta_data.result.id}/"
        assert row["meta_result-label"] == "Result 1"
        assert row["meta_result-statistical_metric"] == "relative risk"
        assert row["meta_result-adjustment_factors"] == "Age"
        assert row["single_result-study"] == meta_data.single_study.id
        assert row["single_result-weight"] == 0.6

    def test_single_result_without_study(self, meta_data):
        df = exports.EpiMetaExporter().get_df(_results(meta_data.assessment))
        row = df.set_index("single_result-exposure_name").loc["Single 2"]
        assert pd.isna(row["single_result-study"])

    def test_no_single_results(self, meta_data):
        meta_data.result.single_results.all().delete()
        df = exports.EpiMetaExporter().get_df(_results(meta_data.assessment))
        assert len(df) == 1

    def test_missing_dates(self, meta_data):
        meta_data.protocol.lit_search_start_date = None
        meta_data.protocol.lit_search_end_date = None
        meta_data.protocol.save()
        df = exports.EpiMetaExporter().get_df(_results(meta_data.assessment))
        assert df["meta_protocol-lit_search_start_date"].isna().all()
        assert df["meta_protocol-lit_search_end_date"].isna().all()

    def test_prepare_df_missing_columns(self):
        export = exports.MetaProtocolExport("meta_protocol", "protocol", include=("pk",))
        df = pd.DataFrame({"meta_protocol-pk": [1]})
        assert export.prepare_df(df).equals(df)

    def test_prepare_df_dates(self):
        export = exports.MetaProtocolExport("meta_protocol", "protocol")
        df = pd.DataFrame(
            {
                "meta_protocol-lit_search_start_date": [datetime.date(2001, 2, 3), None],
                "meta_protocol-lit_search_end_date": [None, datetime.date(2004, 5, 6)],
            }
        )
        out = export.prepare_df(df)
        assert out["meta_protocol-lit_search_start_date"].iloc[0] == "2001-02-03"
        assert pd.isna(out["meta_protocol-lit_search_start_date"].iloc[1])
        assert out["meta_protocol-lit_search_end_date"].iloc[1] == "2004-05-06"


@pytest.mark.django_db
class TestMetaResultFlatComplete:
    def test_export(self, meta_data):
        export = exports.MetaResultFlatComplete(
            _results(meta_data.assessment), filename="test"
        ).build_export()
        assert export.filename == "test"
        assert len(export.df) == 2
        assert "meta_result-label" in export.df.columns

    def test_empty(self, meta_data):
        other = build_epimeta_data()
        export = exports.MetaResultFlatComplete(
            _results(other.assessment).none(), filename="test"
        ).build_export()
        assert len(export.df) == 0


@pytest.mark.django_db
class TestMetaResultFlatDataPivot:
    def test_columns_and_values(self, meta_data):
        export = exports.MetaResultFlatDataPivot(
            _results(meta_data.assessment), filename="test"
        ).build_export()
        df = export.df
        assert len(df) == 1
        row = df.iloc[0]
        assert row["key"] == meta_data.result.id
        assert row["study id"] == meta_data.study.id
        assert row["study name"] == "Foo et al. 2020"
        assert row["study published"]
        assert row["protocol name"] == "Protocol 1"
        assert row["protocol type"] == "Meta-analysis"
        assert row["total references"] == 100
        assert row["identified references"] == 10
        assert row["meta result label"] == "Result 1"
        assert row["health outcome"] == "asthma"
        assert row["exposure"] == "folic acid"
        assert row["result references"] == 3
        assert row["statistical metric"] == "relative risk"
        assert row["statistical metric abbreviation"] == "RR"
        assert row["N"] == 1000
        assert row["estimate"] == 1.5
        assert row["lower CI"] == 1.1
        assert row["upper CI"] == 2.0
        assert row["CI units"] == 0.95
        assert row["heterogeneity"] == "I2=0%"
