import pandas as pd
import pytest
from model_bakery import baker

from hawc.apps.invitro import constants, exports, models

from .data import build_invitro_data


@pytest.fixture
def no_groups(iv_data):
    """An endpoint with no dose-groups, benchmarks, or category."""
    return baker.make(
        "invitro.IVEndpoint",
        assessment=iv_data.assessment,
        experiment=iv_data.experiment,
        chemical=iv_data.chemical,
        name="Endpoint 2",
        assay_type="assay",
        short_description="desc",
        effect="effect 2",
        additional_fields="{}",
    )


def _endpoints(assessment):
    return models.IVEndpoint.objects.filter(assessment=assessment).order_by("id")


class TestPercentControl:
    @pytest.mark.parametrize(
        ("mu_1", "mu_2"),
        [(None, 1), (1, None), (0, 1), (1, 0), (-1, 1)],
    )
    def test_not_computable(self, mu_1, mu_2):
        assert exports.percent_control(5, mu_1, 1, 5, mu_2, 1) == (None, None, None)

    @pytest.mark.parametrize(("n_1", "sd_1", "n_2", "sd_2"), [(None, 1, 5, 1), (5, 0, 5, 1)])
    def test_mean_only(self, n_1, sd_1, n_2, sd_2):
        mean, low, high = exports.percent_control(n_1, 100, sd_1, n_2, 50, sd_2)
        assert mean == pytest.approx(-50)
        assert low is None
        assert high is None

    def test_confidence_interval(self):
        mean, low, high = exports.percent_control(6, 100, 10, 6, 50, 5)
        assert mean == pytest.approx(-50)
        assert low < mean < high
        # symmetric around the mean
        assert (mean - low) == pytest.approx(high - mean)


@pytest.mark.django_db
class TestCategories:
    def test_assessment_categories(self, iv_data):
        child = models.IVEndpointCategory.objects.get(pk=iv_data.category.pk).add_child(name="Sub")
        df = exports.assessment_categories(iv_data.assessment.id)
        assert list(df.columns) == ["Category 1", "Category 2"]
        assert df.loc[iv_data.category.id].tolist() == ["Category 1", "-"]
        assert df.loc[child.id].tolist() == ["Category 1", "Sub"]

    def test_handle_categories(self, iv_data, no_groups):
        df = pd.DataFrame(
            {"iv_endpoint-id": [1, 2], "iv_endpoint-category_id": [iv_data.category.id, None]}
        )
        out = exports.handle_categories(df, iv_data.assessment.id)
        assert "iv_endpoint-category_id" not in out.columns
        assert out["Category 1"].tolist()[0] == "Category 1"
        assert pd.isna(out["Category 1"].tolist()[1])

    def test_handle_categories_none_defined(self, db):
        assessment = baker.make("assessment.Assessment")
        df = pd.DataFrame({"iv_endpoint-id": [1], "iv_endpoint-category_id": [None]})
        out = exports.handle_categories(df, assessment.id)
        assert list(out.columns) == ["iv_endpoint-id"]


@pytest.mark.django_db
class TestModelExports:
    def test_endpoint_exporter(self, iv_data, no_groups):
        df = exports.InvitroExporter().get_df(_endpoints(iv_data.assessment))
        assert len(df) == 4  # 3 dose-groups for endpoint 1 (1 benchmark), 1 for endpoint 2
        row = df.sort_values("iv_endpoint_group-dose").iloc[0]  # the control group
        assert row["study-short_citation"] == "Foo et al. 2020"
        assert row["iv_chemical-name"] == "Bisphenol A"
        assert row["iv_chemical-dtxsid_id"] == iv_data.dtxsid.dtxsid
        assert row["iv_experiment-metabolic_activation"] == "without metabolic activation"
        assert row["iv_experiment-dose_units"] == iv_data.dose_units.name
        assert row["iv_cell_type-sex"] == "Female"
        assert row["iv_endpoint-monotonicity"] == "--"
        assert row["iv_endpoint-overall_pattern"] == "not-available"
        assert row["iv_endpoint-trend_test"] == "not reported"
        assert row["iv_endpoint-observation_time_units"] == "not-reported"
        assert row["iv_endpoint-effects"] == iv_data.effect_tag.name
        assert row["iv_endpoint_group-significant_control"] == "not reported"
        assert row["iv_endpoint_group-cytotoxicity_observed"] == "not reported"
        assert row["iv_benchmark-benchmark"] == "IC50"
        assert "iv_endpoint-data_type" not in df.columns

    def test_group_exporter(self, iv_data):
        df = exports.InvitroGroupExporter().get_df(_endpoints(iv_data.assessment))
        df = df.sort_values("iv_endpoint_group-dose")
        assert df["iv_endpoint_group-dose"].tolist() == [0.0, 10.0, 100.0]
        assert df["iv_endpoint_group-significant_control"].tolist() == [
            "not reported",
            "not significant",
            "p ≤ 0.05",
        ]
        assert df["iv_endpoint_group-difference_control"].tolist() == ["nc", "-", "-"]
        assert "iv_endpoint_group-difference_control_display" not in df.columns
        assert "iv_endpoint-data_type" in df.columns

    @pytest.mark.parametrize(
        ("value", "expected"),
        [(True, "observed"), (False, "not observed"), (None, "not reported")],
    )
    def test_observation_display(self, iv_data, value, expected):
        group = iv_data.groups[0]
        group.cytotoxicity_observed = value
        group.precipitation_observed = value
        group.save()
        df = exports.InvitroGroupExporter().get_df(_endpoints(iv_data.assessment))
        df = df.set_index("iv_endpoint_group-id")
        assert df.loc[group.id, "iv_endpoint_group-cytotoxicity_observed"] == expected
        assert df.loc[group.id, "iv_endpoint_group-precipitation_observed"] == expected


@pytest.mark.django_db
class TestDataPivotEndpoint:
    def _export(self, assessment):
        queryset = _endpoints(assessment)
        return exports.DataPivotEndpoint(
            queryset, filename="test", assessment=assessment
        ).build_export()

    def test_columns_and_values(self, iv_data):
        export = self._export(iv_data.assessment)
        assert export.filename == "test"
        df = export.df
        assert len(df) == 1
        row = df.iloc[0]
        assert row["study name"] == "Foo et al. 2020"
        assert row["chemical name"] == "Bisphenol A"
        assert row["chemical CAS"] == "80-05-7"
        assert row["cell type"] == "HeLa"
        assert row["IVEndpoint name"] == "Endpoint 1"
        assert row["Metabolic activation"] == "without metabolic activation"
        assert row["Category 1"] == "Category 1"
        assert row["key"] == iv_data.endpoint.id
        assert "iv_endpoint-category_id" not in df.columns

    def test_dose_groups(self, iv_data):
        row = self._export(iv_data.assessment).df.iloc[0]
        assert row["number of doses"] == 2  # control is excluded
        assert row["minimum dose"] == 10.0
        assert row["maximum dose"] == 100.0
        assert row["NOEL"] == 0.0
        assert row["LOEL"] == 10.0
        assert row["Dose 1"] == 10.0
        assert row["Dose 2"] == 100.0
        assert row["Change Control 1"] == "decrease"
        assert row["Significant 1"] == "not significant"
        assert row["Significant 2"] == "p ≤ 0.05"
        assert "Dose 3" not in row

    def test_unset_noel_loel(self, iv_data):
        iv_data.endpoint.NOEL = -999
        iv_data.endpoint.LOEL = -999
        iv_data.endpoint.save()
        row = self._export(iv_data.assessment).df.iloc[0]
        assert pd.isna(row["NOEL"])
        assert pd.isna(row["LOEL"])

    def test_no_dose_groups(self, iv_data, no_groups):
        df = self._export(iv_data.assessment).df
        assert len(df) == 2
        row = df.loc[df["IVEndpoint name"] == "Endpoint 2"].iloc[0]
        assert row["number of doses"] == 0
        assert pd.isna(row["minimum dose"])
        assert pd.isna(row["NOEL"])
        assert pd.isna(row["Category 1"])
        assert "Benchmark Type 1" not in df.columns or pd.isna(row["Benchmark Type 1"])

    def test_benchmarks(self, iv_data):
        baker.make("invitro.IVBenchmark", endpoint=iv_data.endpoint, benchmark="IC10", value=12.5)
        df = self._export(iv_data.assessment).df
        assert len(df) == 1
        row = df.iloc[0]
        assert row["Benchmark Type 1"] == "IC50"
        assert row["Benchmark Value 1"] == 68.4
        assert row["Benchmark Type 2"] == "IC10"
        assert row["Benchmark Value 2"] == 12.5

    def test_empty(self, iv_data):
        other = baker.make("assessment.Assessment")
        df = (
            exports.DataPivotEndpoint(
                models.IVEndpoint.objects.none(), filename="test", assessment=other
            )
            .build_export()
            .df
        )
        assert df.empty

    def test_risk_of_bias_columns(self, iv_data, materialized_views):
        metric = baker.make(
            "riskofbias.RiskOfBiasMetric",
            domain__assessment=iv_data.assessment,
            required_invitro=True,
            responses=1,  # high/low risk of bias
            name="Metric 1",
        )
        review = baker.make(
            "riskofbias.RiskOfBias",
            study=iv_data.study,
            final=True,
            active=True,
            author=baker.make("myuser.HAWCUser"),
        )
        baker.make(
            "riskofbias.RiskOfBiasScore",
            riskofbias=review,
            metric=metric,
            score=12,  # probably low risk of bias
        )
        materialized_views()
        df = self._export(iv_data.assessment).df
        assert any("Metric 1" in column for column in df.columns)


@pytest.mark.django_db
class TestDataPivotEndpointGroup:
    def _export(self, assessment):
        queryset = _endpoints(assessment)
        return exports.DataPivotEndpointGroup(
            queryset, filename="test", assessment=assessment
        ).build_export()

    def test_columns_and_values(self, iv_data):
        df = self._export(iv_data.assessment).df
        assert len(df) == 3
        assert df["dose"].tolist() == [0.0, 10.0, 100.0]
        assert df["dose index"].tolist() == [0, 1, 2]
        assert df["N"].tolist() == [6, 6, 6]
        assert df["response"].tolist() == [100.0, 80.0, 50.0]
        assert df["change from control"].tolist() == ["↔", "↓", "↓"]
        assert df["significant from control"].tolist() == [
            "not reported",
            "not significant",
            "p ≤ 0.05",
        ]
        assert df["cytotoxicity observed"].tolist() == ["not reported"] * 3
        assert df["study name"].unique().tolist() == ["Foo et al. 2020"]
        assert df["chemical name"].unique().tolist() == ["Bisphenol A"]
        assert df["Category 1"].unique().tolist() == ["Category 1"]
        for dropped in (
            "iv_endpoint-data_type",
            "iv_endpoint_group-id",
            "iv_endpoint-variance_type",
        ):
            assert dropped not in df.columns

    def test_dose_summary(self, iv_data):
        df = self._export(iv_data.assessment).df
        assert df["low_dose"].unique().tolist() == [10.0]
        assert df["high_dose"].unique().tolist() == [100.0]
        assert df["NOEL"].unique().tolist() == [0.0]
        assert df["LOEL"].unique().tolist() == [10.0]

    def test_unset_noel_loel(self, iv_data):
        iv_data.endpoint.NOEL = -999
        iv_data.endpoint.LOEL = -999
        iv_data.endpoint.save()
        df = self._export(iv_data.assessment).df
        assert df["NOEL"].isna().all()
        assert df["LOEL"].isna().all()

    def test_percent_control(self, iv_data):
        df = self._export(iv_data.assessment).df
        assert df["percent control mean"].tolist() == pytest.approx([0, -20, -50])
        assert df["percent control low"].notna().all()
        assert df["percent control high"].notna().all()
        assert df["stdev"].tolist() == [10.0, 8.0, 5.0]

    def test_standard_error(self, iv_data):
        iv_data.endpoint.variance_type = constants.VarianceType.SE
        iv_data.endpoint.save()
        df = self._export(iv_data.assessment).df
        assert df["stdev"].tolist() == pytest.approx([24.4949, 19.5959, 12.2474], abs=1e-4)

    def test_dichotomous_has_no_percent_control(self, iv_data):
        iv_data.endpoint.data_type = constants.DataType.DICHOTOMOUS
        iv_data.endpoint.save()
        df = self._export(iv_data.assessment).df
        assert "percent control mean" not in df.columns

    def test_endpoints_without_groups_excluded(self, iv_data, no_groups):
        df = self._export(iv_data.assessment).df
        assert df["IVEndpoint name"].unique().tolist() == ["Endpoint 1"]

    def test_empty(self, db):
        other = baker.make("assessment.Assessment")
        export = exports.DataPivotEndpointGroup(
            models.IVEndpoint.objects.none(), filename="test", assessment=other
        ).build_export()
        assert export.df.empty


@pytest.mark.django_db
class TestOtherAssessment:
    def test_only_requested_assessment_exported(self, iv_data):
        other = build_invitro_data()
        df = (
            exports.DataPivotEndpoint(
                _endpoints(other.assessment), filename="test", assessment=other.assessment
            )
            .build_export()
            .df
        )
        assert df["key"].tolist() == [other.endpoint.id]
