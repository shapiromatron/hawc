import numpy as np
import pandas as pd
import pytest
from django.contrib.contenttypes.models import ContentType
from model_bakery import baker

from hawc.apps.epi import constants, exports, models
from hawc.apps.materialized.models import FinalRiskOfBiasScore


def _outcomes(epi_data):
    return models.Outcome.objects.filter(assessment=epi_data.assessment)


def _is_missing(value) -> bool:
    return value is None or (not isinstance(value, str) and pd.isna(value))


@pytest.fixture
def rob(epi_data):
    """A final risk of bias score for a metric required for epi, and one which is not."""
    final = baker.make("riskofbias.RiskOfBias", study=epi_data.study, final=True, active=True)
    domain = baker.make("riskofbias.RiskOfBiasDomain", assessment=epi_data.assessment, name="Dom")
    metric_args = dict(
        domain=domain,
        responses=1,
        required_animal=False,
        required_invitro=False,
        required_epi=False,
        use_short_name=False,
    )
    metric = baker.make(
        "riskofbias.RiskOfBiasMetric", name="Confounding", **{**metric_args, "required_epi": True}
    )
    animal_metric = baker.make(
        "riskofbias.RiskOfBiasMetric",
        name="Animal only",
        **{**metric_args, "required_animal": True},
    )
    # saving metrics creates a score for each review, if required for the study type
    final.scores.filter(metric=metric).update(score=16, is_default=True)
    final.scores.update_or_create(metric=animal_metric, defaults=dict(score=16, is_default=True))
    FinalRiskOfBiasScore.refresh(force=True)
    return metric


def test_percent_control():
    # fully specified
    mean, low, high = exports.percent_control(50, 10.0, 1.0, 50, 12.0, 1.0)
    assert mean == pytest.approx(20.0)
    assert low < mean < high
    assert low == pytest.approx(mean - 1.96 * 100 * 0.1 * np.sqrt(1 / 50 + 1.44 / 50), rel=1e-6)
    # a standard deviation or sample size is missing; only the mean can be calculated
    assert exports.percent_control(50, 10.0, None, 50, 12.0, 1.0) == (
        pytest.approx(20.0),
        None,
        None,
    )
    assert exports.percent_control(50, 10.0, 1.0, 50, 12.0, 0) == (pytest.approx(20.0), None, None)
    assert exports.percent_control(None, 10.0, 1.0, 50, 12.0, 1.0) == (
        pytest.approx(20.0),
        None,
        None,
    )
    # a control mean of zero or missing means can't be compared
    assert exports.percent_control(50, 0, 1.0, 50, 12.0, 1.0) == (None, None, None)
    assert exports.percent_control(50, None, 1.0, 50, 12.0, 1.0) == (None, None, None)
    assert exports.percent_control(50, 10.0, 1.0, 50, None, 1.0) == (None, None, None)
    # a decrease
    mean, low, high = exports.percent_control(50, 10.0, 1.0, 50, 5.0, 1.0)
    assert mean == pytest.approx(-50.0)
    assert low < high


@pytest.mark.django_db
class TestEpiExporter:
    def test_columns(self, epi_data):
        df = exports.EpiExporter().get_df(_outcomes(epi_data))
        prefixes = {c.split("-")[0] for c in df.columns}
        assert prefixes == {
            "study",
            "sp",
            "outcome",
            "exposure",
            "cs",
            "metric",
            "result",
            "group",
            "result_group",
        }
        # tags are excluded from the result module
        assert "result-tags" not in df.columns
        assert "result-adjustment_factors" in df.columns

    def test_one_row_per_group_result(self, epi_data):
        df = exports.EpiExporter().get_df(_outcomes(epi_data))
        assert len(df) == 2
        assert df["group-name"].tolist() == ["Low", "High"]
        assert df["result_group-id"].tolist() == [gr.id for gr in epi_data.group_results]

    def test_values(self, epi_data):
        d = epi_data
        df = exports.EpiExporter().get_df(_outcomes(d))
        row = df.iloc[0]
        assert row["study-id"] == d.study.id
        assert row["study-short_citation"] == "Foo et al. 2020"
        assert row["sp-id"] == d.study_population.id
        assert row["sp-url"] == f"/epi/study-population/{d.study_population.id}/"
        assert row["sp-name"] == "Population 1"
        assert row["sp-design"] == "Cohort"
        assert row["sp-age_profile"] == "Adults"
        assert row["sp-source"] == "Registry"
        assert row["sp-countries"] == "United States"
        assert row["sp-region"] == "Midwest"
        assert row["sp-eligible_n"] == 300
        assert row["sp-invited_n"] == 200
        assert row["sp-participant_n"] == 100
        assert row["sp-inclusion_criteria"] == "Adult"
        assert row["sp-exclusion_criteria"] == "Pregnant"
        assert row["sp-confounding_criteria"] == "Smoking"
        assert row["sp-created"].startswith(str(d.study_population.created.year))
        assert row["outcome-id"] == d.outcome.id
        assert row["outcome-url"] == f"/epi/outcome/{d.outcome.id}/"
        assert row["outcome-name"] == "Outcome 1"
        assert row["outcome-effects"] == ""
        assert row["outcome-system"] == "Cardiovascular"
        assert row["outcome-diagnostic"] == "medical records"
        assert row["outcome-outcome_n"] == 90
        assert row["exposure-id"] == d.exposure.id
        assert row["exposure-url"] == f"/epi/exposure/{d.exposure.id}/"
        assert row["exposure-oral"] is np.True_ or row["exposure-oral"] is True
        assert not row["exposure-inhalation"]
        assert row["exposure-metric_units_id"] == d.units.id
        assert row["exposure-metric_units_name"] == "ng/mL"
        assert row["exposure-analytical_method"] == "LC-MS"
        assert row["cs-id"] == d.comparison_set.id
        assert row["cs-url"] == f"/epi/comparison-set/{d.comparison_set.id}/"
        assert row["cs-name"] == "Comparison set 1"
        assert row["metric-id"] == d.metric.id
        assert row["metric-name"] == "Odds Ratio (test)"
        assert row["metric-abbreviation"] == "OR"
        assert row["result-id"] == d.result.id
        assert row["result-name"] == "Result 1"
        assert row["result-dose_response"] == "monotonic"
        assert row["result-statistical_power"] == "not reported or calculated"
        assert row["result-estimate_type"] == "mean"
        assert row["result-variance_type"] == "SD"
        assert row["result-adjustment_factors"] == "Age"
        assert row["result-adjustment_factors_considered"] == ""
        assert row["result-ci_units"] == 0.95
        assert row["group-id"] == d.group_1.id
        assert row["group-group_id"] == 0
        assert row["group-name"] == "Low"
        assert row["group-sex"] == "Male and Female"
        assert row["group-ethnicities"] == "Ethnicity 1"
        assert row["group-isControl"]
        assert row["result_group-id"] == d.group_results[0].id
        assert row["result_group-n"] == 50
        assert row["result_group-estimate"] == 1.0
        assert row["result_group-lower_bound_interval"] == 0.5
        assert row["result_group-upper_bound_interval"] == 1.5
        assert row["result_group-p_value_qualifier"] == "="
        assert row["result_group-p_value"] == 0.05
        assert row["result_group-main_finding_support"] == "supportive"
        assert not row["result_group-is_main_finding"]
        assert df.iloc[1]["result_group-is_main_finding"]
        assert df.iloc[1]["group-ethnicities"] == ""

    def test_multiple_related_objects(self, epi_data):
        d = epi_data
        # several countries, criteria, tags, and adjustment factors are aggregated into one row
        other_country = baker.make("epi.Country", code="XQ", name="Quuxland")
        d.study_population.countries.add(other_country)
        for description, criteria_type in [
            ("Over 40", constants.CriteriaType.I),
            ("Resident", constants.CriteriaType.I),
            ("Diabetic", constants.CriteriaType.E),
            ("BMI", constants.CriteriaType.C),
        ]:
            baker.make(
                "epi.StudyPopulationCriteria",
                study_population=d.study_population,
                criteria=baker.make(
                    "epi.Criteria", assessment=d.assessment, description=description
                ),
                criteria_type=criteria_type,
            )
        tag = baker.make("assessment.EffectTag", name="Tag 2", slug="tag-2")
        d.outcome.effects.add(d.effect_tag, tag)
        baker.make(
            "epi.ResultAdjustmentFactor",
            result=d.result,
            adjustment_factor=baker.make(
                "epi.AdjustmentFactor", assessment=d.assessment, description="Sex"
            ),
            included_in_final_model=False,
        )
        d.group_1.ethnicities.add(baker.make("epi.Ethnicity", name="Ethnicity 2"))

        df = exports.EpiExporter().get_df(_outcomes(d))
        assert len(df) == 2
        row = df.iloc[0]
        split = lambda value: set(value.split("|"))  # noqa: E731
        assert split(row["sp-countries"]) == {"United States", "Quuxland"}
        assert split(row["sp-inclusion_criteria"]) == {"Adult", "Over 40", "Resident"}
        assert split(row["sp-exclusion_criteria"]) == {"Pregnant", "Diabetic"}
        assert split(row["sp-confounding_criteria"]) == {"Smoking", "BMI"}
        assert split(row["outcome-effects"]) == {"Tag 1", "Tag 2"}
        assert row["result-adjustment_factors"] == "Age"
        assert row["result-adjustment_factors_considered"] == "Sex"
        assert split(row["group-ethnicities"]) == {"Ethnicity 1", "Ethnicity 2"}

    def test_outcome_level_comparison_set(self, epi_data):
        d = epi_data
        cs = baker.make(
            "epi.ComparisonSet",
            study_population=None,
            outcome=d.outcome,
            exposure=None,
            name="Outcome set",
        )
        group = baker.make("epi.Group", comparison_set=cs, group_id=0, name="Only", numeric=None)
        result = baker.make(
            "epi.Result", outcome=d.outcome, comparison_set=cs, metric=d.metric, name="Result 2"
        )
        baker.make(
            "epi.GroupResult",
            result=result,
            group=group,
            n=10,
            estimate=3,
            lower_ci=None,
            upper_ci=None,
            lower_range=2,
            upper_range=4,
        )
        df = exports.EpiExporter().get_df(_outcomes(d))
        row = df.loc[df["result-id"] == result.id].iloc[0]
        assert len(df) == 3
        assert row["cs-name"] == "Outcome set"
        assert row["group-name"] == "Only"
        assert _is_missing(row["exposure-id"])
        assert _is_missing(row["exposure-name"])
        # ranges are used when confidence intervals are not available
        assert row["result_group-lower_bound_interval"] == 2
        assert row["result_group-upper_bound_interval"] == 4

    def test_result_without_group_results(self, epi_data):
        d = epi_data
        result = baker.make(
            "epi.Result",
            outcome=d.outcome,
            comparison_set=d.comparison_set,
            metric=d.metric,
            name="Empty",
        )
        df = exports.EpiExporter().get_df(_outcomes(d))
        row = df.loc[df["result-id"] == result.id].iloc[0]
        assert len(df) == 3
        assert _is_missing(row["result_group-id"])

    def test_outcome_without_results(self, epi_data):
        outcome = baker.make(
            "epi.Outcome",
            assessment=epi_data.assessment,
            study_population=epi_data.study_population,
            name="Lonely",
        )
        df = exports.EpiExporter().get_df(_outcomes(epi_data))
        row = df.loc[df["outcome-id"] == outcome.id].iloc[0]
        assert row["outcome-name"] == "Lonely"
        assert _is_missing(row["result-id"])

    def test_filtered_to_assessment(self, epi_data):
        other = baker.make("assessment.Assessment")
        df = exports.EpiExporter().get_df(models.Outcome.objects.filter(assessment=other))
        assert len(df) == 0


@pytest.mark.django_db
class TestOutcomeComplete:
    def test_build_export(self, epi_data):
        export = exports.OutcomeComplete(_outcomes(epi_data), filename="epi-test").build_export()
        assert export.filename == "epi-test"
        assert len(export.df) == 2
        assert export.df.iloc[0]["outcome-name"] == "Outcome 1"
        assert export.metadata is None


@pytest.mark.django_db
class TestEpiDataPivotExporter:
    def test_columns(self, epi_data):
        df = exports.EpiDataPivotExporter().get_df(_outcomes(epi_data))
        assert len(df) == 2
        assert "ct-estimate" in df.columns
        assert "sp-name" in df.columns
        # only a subset of columns is included
        assert "sp-url" not in df.columns
        assert "study-full_citation" not in df.columns
        assert "exposure-url" not in df.columns
        assert "group-sex" not in df.columns

    def test_central_tendency(self, epi_data):
        df = exports.EpiDataPivotExporter().get_df(_outcomes(epi_data))
        row = df.iloc[0]
        assert row["ct-estimate"] == 1.5
        assert row["ct-estimate_type"] == "mean"
        assert row["ct-variance"] == 0.2
        assert row["ct-variance_type"] == "SD"
        assert row["ct-lower_ci"] == 1.0
        assert row["ct-upper_ci"] == 2.0
        assert row["ct-lower_bound_interval"] == 1.0
        assert row["ct-upper_bound_interval"] == 2.0
        assert _is_missing(row["ct-lower_range"])

    def test_central_tendency_range_fallback(self, epi_data):
        ct = epi_data.central_tendency
        ct.lower_ci = ct.upper_ci = None
        ct.lower_range = 0.5
        ct.upper_range = 3.0
        ct.save()
        row = exports.EpiDataPivotExporter().get_df(_outcomes(epi_data)).iloc[0]
        assert row["ct-lower_bound_interval"] == 0.5
        assert row["ct-upper_bound_interval"] == 3.0

    def test_multiple_central_tendencies(self, epi_data):
        baker.make(
            "epi.CentralTendency",
            exposure=epi_data.exposure,
            estimate=9,
            estimate_type=constants.EstimateType.MEDIAN,
            variance_type=constants.VarianceType.SEM,
        )
        df = exports.EpiDataPivotExporter().get_df(_outcomes(epi_data))
        assert len(df) == 4
        assert set(df["ct-estimate_type"]) == {"mean", "median"}

    def test_exposure_without_central_tendency(self, epi_data):
        epi_data.central_tendency.delete()
        df = exports.EpiDataPivotExporter().get_df(_outcomes(epi_data))
        assert len(df) == 2
        assert df["ct-estimate"].isna().all()


@pytest.mark.django_db
class TestOutcomeDataPivot:
    def _df(self, epi_data) -> pd.DataFrame:
        return exports.OutcomeDataPivot(_outcomes(epi_data)).build_df()

    def test_columns(self, epi_data):
        df = self._df(epi_data)
        assert len(df) == 2
        for column in [
            "study id",
            "study name",
            "study identifier",
            "study published",
            "study population id",
            "study population name",
            "study population age profile",
            "study population source",
            "design",
            "countries",
            "outcome id",
            "outcome name",
            "outcome system",
            "outcome effect",
            "outcome effect subtype",
            "diagnostic",
            "age of outcome measurement",
            "tags",
            "comparison set id",
            "comparison set name",
            "exposure id",
            "exposure name",
            "exposure metric",
            "exposure measured",
            "dose units",
            "age of exposure",
            "exposure estimate",
            "exposure estimate type",
            "exposure variance",
            "exposure variance type",
            "exposure lower bound interval",
            "exposure upper bound interval",
            "exposure lower ci",
            "exposure upper ci",
            "exposure lower range",
            "exposure upper range",
            "result id",
            "result name",
            "result population description",
            "result tags",
            "statistical metric",
            "statistical metric abbreviation",
            "statistical metric description",
            "result summary",
            "dose response",
            "statistical power",
            "statistical test results",
            "CI units",
            "exposure group order",
            "exposure group name",
            "exposure group comparison name",
            "exposure group numeric",
            "result group id",
            "N",
            "estimate",
            "lower CI",
            "upper CI",
            "lower range",
            "upper range",
            "lower bound interval",
            "upper bound interval",
            "variance",
            "statistical significance (numeric)",
            "main finding",
            "main finding support",
            "Reference/Exposure group",
            "Result, summary numerical",
            "key",
            "statistical significance",
            "percent control mean",
            "percent control low",
            "percent control high",
        ]:
            assert column in df.columns, column
        # temporary columns have been removed
        for column in [
            "result_group-p_value_qualifier",
            "result-estimate_type",
            "result-variance_type",
            "group-isControl",
        ]:
            assert column not in df.columns
        assert not any(c.startswith("RoB") for c in df.columns)

    def test_values(self, epi_data):
        d = epi_data
        row = self._df(d).iloc[0]
        assert row["study id"] == d.study.id
        assert row["study name"] == "Foo et al. 2020"
        assert bool(row["study published"]) is True
        assert row["study population name"] == "Population 1"
        assert row["design"] == "Cohort"
        assert row["countries"] == "United States"
        assert row["outcome name"] == "Outcome 1"
        assert row["outcome effect subtype"] == "Systolic"
        assert row["diagnostic"] == "medical records"
        assert row["comparison set name"] == "Comparison set 1"
        assert row["exposure name"] == "Exposure 1"
        assert row["dose units"] == "ng/mL"
        assert row["exposure estimate"] == 1.5
        assert row["exposure estimate type"] == "mean"
        assert row["result name"] == "Result 1"
        assert row["result tags"] == "Tag 1"
        assert row["statistical metric"] == "Odds Ratio (test)"
        assert row["statistical metric abbreviation"] == "OR"
        assert row["dose response"] == "monotonic"
        assert row["exposure group order"] == 0
        assert row["exposure group name"] == "Low"
        assert row["exposure group comparison name"] == "Q1"
        assert row["exposure group numeric"] == 1.0
        assert row["result group id"] == d.group_results[0].id
        assert row["key"] == d.group_results[0].id
        assert row["N"] == 50
        assert row["estimate"] == 1.0
        assert row["lower CI"] == 0.5
        assert row["upper CI"] == 1.5
        assert row["lower bound interval"] == 0.5
        assert row["upper bound interval"] == 1.5
        assert row["statistical significance (numeric)"] == 0.05
        assert row["statistical significance"] == "0.05"
        assert row["main finding support"] == "supportive"
        assert row["Reference/Exposure group"] == "Foo et al. 2020 (Low, n=50)"
        assert row["Result, summary numerical"] == "1.0 (0.5 - 1.5)"
        second = self._df(d).iloc[1]
        assert second["Reference/Exposure group"] == "Foo et al. 2020 (High, n=50)"
        assert bool(second["main finding"]) is True

    def test_percent_control(self, epi_data):
        df = self._df(epi_data)
        assert df["percent control mean"].tolist() == pytest.approx([0.0, 100.0])
        assert df["percent control low"].iloc[0] == pytest.approx(
            -df["percent control high"].iloc[0]
        )
        assert df["percent control low"].iloc[1] < 100 < df["percent control high"].iloc[1]

    def test_percent_control_uses_first_group_without_control(self, epi_data):
        epi_data.group_1.isControl = False
        epi_data.group_1.save()
        df = self._df(epi_data)
        assert df["percent control mean"].tolist() == pytest.approx([0.0, 100.0])

    def test_percent_control_uses_marked_control(self, epi_data):
        epi_data.group_1.isControl = False
        epi_data.group_1.save()
        epi_data.group_2.isControl = True
        epi_data.group_2.save()
        df = self._df(epi_data)
        assert df["percent control mean"].tolist() == pytest.approx([-50.0, 0.0])

    def test_percent_control_requires_mean_or_median(self, epi_data):
        epi_data.result.estimate_type = constants.EstimateType.OT
        epi_data.result.save()
        df = self._df(epi_data)
        assert df["percent control mean"].isna().all()

    def test_percent_control_requires_known_variance_type(self, epi_data):
        epi_data.result.variance_type = constants.VarianceType.GSD
        epi_data.result.save()
        df = self._df(epi_data)
        assert df["percent control mean"].isna().all()

    def test_percent_control_with_standard_error(self, epi_data):
        epi_data.result.variance_type = constants.VarianceType.SEM
        epi_data.result.estimate_type = constants.EstimateType.MEDIAN
        epi_data.result.save()
        df = self._df(epi_data)
        assert df["percent control mean"].tolist() == pytest.approx([0.0, 100.0])
        assert df["percent control low"].notna().all()

    def test_percent_control_by_result(self, epi_data):
        # a second result is compared against its own control group
        d = epi_data
        result = baker.make(
            "epi.Result",
            outcome=d.outcome,
            comparison_set=d.comparison_set,
            metric=d.metric,
            estimate_type=constants.EstimateType.MEAN,
            variance_type=constants.VarianceType.SD,
        )
        for group, estimate in [(d.group_1, 10.0), (d.group_2, 15.0)]:
            baker.make(
                "epi.GroupResult",
                result=result,
                group=group,
                n=20,
                estimate=estimate,
                variance=1.0,
                p_value=None,
            )
        df = self._df(d)
        second = df.loc[df["result id"] == result.id]
        assert second["percent control mean"].tolist() == pytest.approx([0.0, 50.0])
        first = df.loc[df["result id"] == d.result.id]
        assert first["percent control mean"].tolist() == pytest.approx([0.0, 100.0])

    @pytest.mark.parametrize(
        ("qualifier", "p_value", "expected"),
        [
            ("=", 0.05, "0.05"),
            ("-", 0.5, "0.5"),
            ("<", 0.01, "<0.01"),
            (">", 0.5, ">0.5"),
            ("<", None, "<"),
            ("-", None, "n.s."),
        ],
    )
    def test_statistical_significance(self, epi_data, qualifier, p_value, expected):
        group_result = epi_data.group_results[0]
        group_result.p_value_qualifier = qualifier
        group_result.p_value = p_value
        group_result.save()
        df = self._df(epi_data)
        assert df.iloc[0]["statistical significance"] == expected

    @pytest.mark.parametrize(
        ("variance_type", "expected_change"),
        [
            (constants.VarianceType.SD, 2.0096 * 1.0 / np.sqrt(50)),
            (constants.VarianceType.SE, 2.0096 * 1.0),
            (constants.VarianceType.SEM, 2.0096 * 1.0),
        ],
    )
    def test_calculated_confidence_intervals(self, epi_data, variance_type, expected_change):
        epi_data.result.variance_type = variance_type
        epi_data.result.save()
        self._clear_cis(epi_data, variance=1.0)
        df = self._df(epi_data)
        for i, estimate in enumerate([1.0, 2.0]):
            assert df.iloc[i]["lower CI"] == pytest.approx(estimate - expected_change, abs=1e-3)
            assert df.iloc[i]["upper CI"] == pytest.approx(estimate + expected_change, abs=1e-3)

    @pytest.mark.parametrize(
        "changes",
        [
            {"n": None},
            {"n": 0},
            {"variance": None},
            {"estimate": None},
        ],
    )
    def test_confidence_intervals_not_calculated(self, epi_data, changes):
        self._clear_cis(epi_data, **changes)
        df = self._df(epi_data)
        assert df["lower CI"].isna().all()
        assert df["upper CI"].isna().all()

    def test_confidence_intervals_not_calculated_for_other_variance(self, epi_data):
        epi_data.result.variance_type = constants.VarianceType.GSD
        epi_data.result.save()
        self._clear_cis(epi_data)
        df = self._df(epi_data)
        assert df["lower CI"].isna().all()
        assert df["upper CI"].isna().all()

    def _clear_cis(self, epi_data, **changes):
        for group_result in epi_data.group_results:
            group_result.lower_ci = group_result.upper_ci = None
            for key, value in changes.items():
                setattr(group_result, key, value)
            group_result.save()

    def test_confidence_interval_range_is_kept(self, epi_data):
        group_result = epi_data.group_results[0]
        group_result.lower_ci = group_result.upper_ci = None
        group_result.lower_range = 0.1
        group_result.upper_range = 2.0
        group_result.save()
        row = self._df(epi_data).iloc[0]
        assert row["lower range"] == 0.1
        assert row["upper range"] == 2.0
        assert row["lower bound interval"] == 0.1
        assert row["upper bound interval"] == 2.0

    def test_multiple_outcomes(self, epi_data):
        d = epi_data
        outcome = baker.make(
            "epi.Outcome",
            assessment=d.assessment,
            study_population=d.study_population,
            name="Outcome 2",
        )
        comparison_set = baker.make(
            "epi.ComparisonSet",
            study_population=None,
            outcome=outcome,
            exposure=None,
            name="Outcome set",
        )
        group = baker.make("epi.Group", comparison_set=comparison_set, group_id=0, name="All")
        result = baker.make(
            "epi.Result",
            outcome=outcome,
            comparison_set=comparison_set,
            metric=d.metric,
            estimate_type=constants.EstimateType.MEAN,
            variance_type=constants.VarianceType.SD,
        )
        baker.make(
            "epi.GroupResult",
            result=result,
            group=group,
            n=10,
            estimate=5,
            variance=1,
            p_value_qualifier=constants.PValueQualifier.NS,
            p_value=None,
        )
        df = self._df(d)
        assert len(df) == 3
        row = df.loc[df["outcome id"] == outcome.id].iloc[0]
        assert row["comparison set name"] == "Outcome set"
        assert _is_missing(row["exposure name"])
        assert row["exposure group name"] == "All"
        assert row["statistical significance"] == "n.s."
        assert row["Reference/Exposure group"] == "Foo et al. 2020 (All, n=10)"
        # lone group is its own control
        assert row["percent control mean"] == 0

    def test_rob(self, epi_data, rob):
        df = self._df(epi_data)
        assert len(df) == 2
        assert "RoB (Dom: Confounding)" in df.columns
        assert "RoB (Dom: Animal only)" not in df.columns
        assert all("Probably low risk of bias" in value for value in df["RoB (Dom: Confounding)"])

    def test_rob_override(self, epi_data, rob):
        d = epi_data
        other = baker.make(
            "epi.Outcome",
            assessment=d.assessment,
            study_population=d.study_population,
            name="Outcome 2",
        )
        comparison_set = baker.make(
            "epi.ComparisonSet", study_population=d.study_population, outcome=None
        )
        group = baker.make("epi.Group", comparison_set=comparison_set, group_id=0)
        result = baker.make(
            "epi.Result",
            outcome=other,
            comparison_set=comparison_set,
            metric=d.metric,
            estimate_type=constants.EstimateType.MEAN,
            variance_type=constants.VarianceType.SD,
        )
        baker.make("epi.GroupResult", result=result, group=group, n=5, estimate=1, variance=1)

        score = rob.scores.get(riskofbias__study=d.study, is_default=True)
        override = baker.make(
            "riskofbias.RiskOfBiasScore",
            riskofbias=score.riskofbias,
            metric=rob,
            is_default=False,
            score=17,
        )
        baker.make(
            "riskofbias.RiskOfBiasScoreOverrideObject",
            score=override,
            content_type=ContentType.objects.get_for_model(models.Outcome),
            object_id=other.id,
        )
        FinalRiskOfBiasScore.refresh(force=True)
        df = self._df(d)
        default = df.loc[df["outcome id"] == d.outcome.id, "RoB (Dom: Confounding)"].iloc[0]
        overridden = df.loc[df["outcome id"] == other.id, "RoB (Dom: Confounding)"].iloc[0]
        assert default != overridden
        assert "Probably low risk of bias" in default

    def test_empty(self, epi_data):
        other = baker.make("assessment.Assessment")
        qs = models.Outcome.objects.filter(assessment=other)
        df = exports.OutcomeDataPivot(qs).build_df()
        assert len(df) == 0
        assert "study name" in df.columns
