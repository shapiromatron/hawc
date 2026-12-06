from types import SimpleNamespace

import pandas as pd
import pytest
from django.core.cache import cache
from model_bakery import baker

from hawc.apps.epi import constants, models, serializers  # noqa: F401  (registers serializers)
from hawc.apps.riskofbias.constants import SCORE_CHOICES_MAP, SCORE_SYMBOLS

from .cache_fixtures import locmem_cache  # noqa: F401


@pytest.mark.django_db
class TestCriteria:
    def test_str(self, epi_data):
        assert str(epi_data.inclusion) == "Adult"

    def test_get_assessment(self, epi_data):
        assert epi_data.inclusion.get_assessment() == epi_data.assessment


@pytest.mark.django_db
class TestCountry:
    def test_str(self, epi_data):
        assert str(epi_data.country) == "United States"


@pytest.mark.django_db
class TestAdjustmentFactor:
    def test_str(self, epi_data):
        assert str(epi_data.adjustment_factor) == "Age"


@pytest.mark.django_db
class TestEthnicity:
    def test_str(self, epi_data):
        assert str(epi_data.ethnicity) == "Ethnicity 1"


@pytest.mark.django_db
class TestStudyPopulation:
    def test_str(self, epi_data):
        assert str(epi_data.study_population) == "Population 1"

    def test_get_assessment(self, epi_data):
        assert epi_data.study_population.get_assessment() == epi_data.assessment

    def test_get_study(self, epi_data):
        assert epi_data.study_population.get_study() == epi_data.study

    def test_get_absolute_url(self, epi_data):
        sp = epi_data.study_population
        assert sp.get_absolute_url() == f"/epi/study-population/{sp.pk}/"

    def test_breadcrumb_parent(self):
        assert models.StudyPopulation.BREADCRUMB_PARENT == "study"

    @pytest.mark.usefixtures("locmem_cache")
    def test_delete_caches(self, epi_data):
        obj = epi_data.study_population
        key = f"{models.StudyPopulation.__module__}.StudyPopulation.{obj.id}"
        cache.set_many({key: 1, f"{key}.json": 2})
        models.StudyPopulation.delete_caches([obj.id])
        assert cache.get(key) is None
        assert cache.get(f"{key}.json") is None

    def test_criteria_properties(self, epi_data):
        sp = epi_data.study_population
        assert list(sp.inclusion_criteria) == [epi_data.inclusion]
        assert list(sp.exclusion_criteria) == [epi_data.exclusion]
        assert list(sp.confounding_criteria) == [epi_data.confounding]

    @pytest.mark.parametrize(
        ("design", "expected"),
        [
            (constants.Design.CO, True),
            (constants.Design.CS, True),
            (constants.Design.CC, False),
            (constants.Design.NC, False),
        ],
    )
    def test_can_create_sets(self, epi_data, design, expected):
        epi_data.study_population.design = design
        assert epi_data.study_population.can_create_sets() is expected


@pytest.mark.django_db
class TestOutcome:
    def test_get_assessment(self, epi_data):
        assert epi_data.outcome.get_assessment() == epi_data.assessment

    def test_get_study(self, epi_data):
        assert epi_data.outcome.get_study() == epi_data.study

    def test_get_absolute_url(self, epi_data):
        assert epi_data.outcome.get_absolute_url() == f"/epi/outcome/{epi_data.outcome.pk}/"

    def test_breadcrumb_parent(self):
        assert models.Outcome.BREADCRUMB_PARENT == "study_population"

    def test_can_create_sets(self, epi_data):
        # outcome-level comparison sets are only for case-control designs
        assert epi_data.outcome.can_create_sets() is False
        epi_data.study_population.design = constants.Design.CC
        assert epi_data.outcome.can_create_sets() is True

    @pytest.mark.usefixtures("locmem_cache")
    def test_get_json_and_delete_caches(self, epi_data):
        outcome = epi_data.outcome
        data = outcome.get_json(json_encode=False)
        assert data["id"] == outcome.id
        assert data["name"] == "Outcome 1"
        assert '"Outcome 1"' in outcome.get_json()

        name = f"hawc.apps.epi.models.Outcome.{outcome.id}"
        assert cache.get(name) is not None
        assert cache.get(f"{name}.json") is not None
        models.Outcome.delete_caches([outcome.id])
        assert cache.get(name) is None
        assert cache.get(f"{name}.json") is None


@pytest.mark.django_db
class TestComparisonSet:
    def test_str(self, epi_data):
        assert str(epi_data.comparison_set) == "Comparison set 1"

    def test_get_assessment(self, epi_data):
        assert epi_data.comparison_set.get_assessment() == epi_data.assessment

    def test_get_study(self, epi_data):
        assert epi_data.comparison_set.get_study() == epi_data.study

    def test_get_absolute_url(self, epi_data):
        cs = epi_data.comparison_set
        assert cs.get_absolute_url() == f"/epi/comparison-set/{cs.pk}/"

    def test_save_requires_exactly_one_parent(self, epi_data):
        for kw in [
            dict(study_population=None, outcome=None),
            dict(study_population=epi_data.study_population, outcome=epi_data.outcome),
        ]:
            with pytest.raises(ValueError, match="outcome or study-population"):
                models.ComparisonSet(name="Invalid", **kw).save()
        assert not models.ComparisonSet.objects.filter(name="Invalid").exists()

    def test_save_valid(self, epi_data):
        for kw in [
            dict(study_population=epi_data.study_population),
            dict(outcome=epi_data.outcome),
        ]:
            cs = models.ComparisonSet(name="Valid", **kw)
            cs.save()
            assert cs.pk is not None

    def test_breadcrumb_parent(self, epi_data):
        assert epi_data.comparison_set.BREADCRUMB_PARENT == "study_population"
        assert models.ComparisonSet(outcome=epi_data.outcome).BREADCRUMB_PARENT == "outcome"
        with pytest.raises(ValueError, match="Undetermined parent"):
            models.ComparisonSet().BREADCRUMB_PARENT  # noqa: B018

    def test_outcome_level_relations(self, epi_data):
        cs = baker.make("epi.ComparisonSet", outcome=epi_data.outcome, study_population=None)
        assert cs.get_assessment() == epi_data.assessment
        assert cs.get_study() == epi_data.study

    def test_get_study_undetermined(self):
        with pytest.raises(ValueError, match="Study cannot be determined"):
            models.ComparisonSet().get_study()


@pytest.mark.django_db
class TestGroup:
    def test_str(self, epi_data):
        assert str(epi_data.group_1) == "Low"

    def test_get_assessment(self, epi_data):
        assert epi_data.group_1.get_assessment() == epi_data.assessment

    def test_get_study(self, epi_data):
        assert epi_data.group_1.get_study() == epi_data.study

    def test_get_absolute_url(self, epi_data):
        assert epi_data.group_1.get_absolute_url() == f"/epi/group/{epi_data.group_1.pk}/"

    def test_breadcrumb_parent(self):
        assert models.Group.BREADCRUMB_PARENT == "comparison_set"


@pytest.mark.django_db
class TestExposure:
    def test_str(self, epi_data):
        assert str(epi_data.exposure) == "Exposure 1"

    def test_get_assessment(self, epi_data):
        assert epi_data.exposure.get_assessment() == epi_data.assessment

    def test_get_study(self, epi_data):
        assert epi_data.exposure.get_study() == epi_data.study

    def test_get_absolute_url(self, epi_data):
        assert epi_data.exposure.get_absolute_url() == f"/epi/exposure/{epi_data.exposure.pk}/"

    def test_breadcrumb_parent(self):
        assert models.Exposure.BREADCRUMB_PARENT == "study_population"

    @pytest.mark.usefixtures("locmem_cache")
    def test_delete_caches(self, epi_data):
        obj = epi_data.exposure
        key = f"{models.Exposure.__module__}.Exposure.{obj.id}"
        cache.set_many({key: 1, f"{key}.json": 2})
        models.Exposure.delete_caches([obj.id])
        assert cache.get(key) is None
        assert cache.get(f"{key}.json") is None


@pytest.mark.django_db
class TestCentralTendency:
    def test_str(self, epi_data):
        assert str(epi_data.central_tendency) == (
            f"{{CT id={epi_data.central_tendency.id}, exposure=Exposure 1}}"
        )

    def test_intervals(self, epi_data):
        ct = epi_data.central_tendency
        assert (ct.lower_bound_interval, ct.upper_bound_interval) == (1.0, 2.0)
        ct.lower_ci = ct.upper_ci = None
        ct.lower_range, ct.upper_range = 0.5, 3.0
        assert (ct.lower_bound_interval, ct.upper_bound_interval) == (0.5, 3.0)


@pytest.mark.django_db
class TestGroupNumericalDescriptions:
    def test_str(self, epi_data):
        assert str(epi_data.description) == "Age"

    def test_get_assessment(self, epi_data):
        assert epi_data.description.get_assessment() == epi_data.assessment

    def test_get_absolute_url(self, epi_data):
        # descriptions link to their group
        assert epi_data.description.get_absolute_url() == epi_data.group_1.get_absolute_url()


@pytest.mark.django_db
class TestResultMetric:
    def test_str(self, epi_data):
        assert str(epi_data.metric) == "Odds Ratio (test)"


@pytest.mark.django_db
class TestResult:
    def test_str(self, epi_data):
        assert str(epi_data.result) == "Result 1"

    def test_get_assessment(self, epi_data):
        assert epi_data.result.get_assessment() == epi_data.assessment

    def test_get_study(self, epi_data):
        assert epi_data.result.get_study() == epi_data.study

    def test_get_absolute_url(self, epi_data):
        assert epi_data.result.get_absolute_url() == f"/epi/result/{epi_data.result.pk}/"

    def test_breadcrumb_parent(self):
        assert models.Result.BREADCRUMB_PARENT == "outcome"

    def test_factors(self, epi_data):
        other = baker.make(
            "epi.AdjustmentFactor", assessment=epi_data.assessment, description="Sex"
        )
        baker.make(
            "epi.ResultAdjustmentFactor",
            result=epi_data.result,
            adjustment_factor=other,
            included_in_final_model=False,
        )
        assert list(epi_data.result.factors_applied) == [epi_data.adjustment_factor]
        assert list(epi_data.result.factors_considered) == [other]

    @pytest.fixture
    def extra(self, epi_data):
        """Add an unpublished study, a result with no exposure, a study without results, and a
        study which isn't an epi study."""
        unpublished = baker.make(
            "study.Study",
            assessment=epi_data.assessment,
            epi=True,
            published=False,
            short_citation="Unpublished 2021",
        )
        population = baker.make(
            "epi.StudyPopulation",
            study=unpublished,
            design=constants.Design.CS,
            source="Survey",
        )
        exposure = baker.make(
            "epi.Exposure",
            study_population=population,
            name="Exposure 2",
            inhalation=True,
            oral=True,
            measured="Air",
            metric="Air concentration",
        )
        outcome = baker.make(
            "epi.Outcome",
            assessment=epi_data.assessment,
            study_population=population,
            system="Respiratory",
            effect="Asthma",
            effect_subtype="",
        )
        comparison_set = baker.make(
            "epi.ComparisonSet", study_population=population, exposure=exposure, outcome=None
        )
        baker.make(
            "epi.Result",
            outcome=outcome,
            comparison_set=comparison_set,
            metric=epi_data.metric,
            name="Result 2",
        )
        comparison_set = baker.make(
            "epi.ComparisonSet",
            study_population=epi_data.study_population,
            outcome=None,
            exposure=None,
        )
        result = baker.make(
            "epi.Result",
            outcome=epi_data.outcome,
            comparison_set=comparison_set,
            metric=epi_data.metric,
            name="Result 3",
        )
        empty = baker.make(
            "study.Study",
            assessment=epi_data.assessment,
            epi=True,
            published=True,
            short_citation="Empty 2022",
        )
        baker.make("study.Study", assessment=epi_data.assessment, epi=False)
        return SimpleNamespace(unpublished=unpublished, result=result, empty=empty)

    def test_heatmap_df(self, epi_data, extra):
        df = models.Result.heatmap_df(epi_data.assessment.id, published_only=False)
        assert isinstance(df, pd.DataFrame)
        assert "overall study evaluation" not in df.columns
        rows = {row["result name"]: row for row in df.to_dict("records")}
        assert list(rows) == ["Result 1", "Result 2", "Result 3"]

        row = rows["Result 1"]
        assert row["study id"] == epi_data.study.id
        assert row["study citation"] == "Foo et al. 2020"
        assert row["study population name"] == "Population 1"
        assert row["study population source"] == "Registry"
        assert row["study design"] == "Cohort"
        assert row["exposure name"] == "Exposure 1"
        assert row["exposure route"] == "oral"
        assert row["exposure measure"] == "Urine"
        assert row["exposure metric"] == "Concentration"
        assert row["system"] == "Cardiovascular"
        assert row["effect"] == "Blood pressure"
        assert row["effect subtype"] == "Systolic"

        assert rows["Result 2"]["study design"] == "Cross-sectional"
        assert rows["Result 2"]["effect subtype"] == ""
        assert rows["Result 2"]["exposure route"] == "inhalation|oral"

        # results without an exposure are retained
        assert rows["Result 3"]["exposure id"] is None or pd.isna(rows["Result 3"]["exposure id"])
        assert rows["Result 3"]["exposure route"] == ""
        assert rows["Result 3"]["exposure measure"] == ""
        assert rows["Result 3"]["exposure metric"] == ""

    def test_heatmap_df_published_only(self, epi_data, extra):
        df = models.Result.heatmap_df(epi_data.assessment.id, published_only=True)
        assert df["result name"].tolist() == ["Result 1", "Result 3"]
        assert df["study id"].unique().tolist() == [epi_data.study.id]

    def test_heatmap_df_overall_evaluation(self, epi_data, extra, materialized_views):
        metric = baker.make(
            "riskofbias.RiskOfBiasMetric",
            domain__assessment=epi_data.assessment,
            domain__is_overall_confidence=True,
            required_epi=True,
            responses=1,
        )
        score = 12  # not reported
        review = baker.make(
            "riskofbias.RiskOfBias",
            study=epi_data.study,
            final=True,
            active=True,
            author=baker.make("myuser.HAWCUser"),
        )
        baker.make("riskofbias.RiskOfBiasScore", riskofbias=review, metric=metric, score=score)
        materialized_views()

        df = models.Result.heatmap_df(epi_data.assessment.id, published_only=False)
        expected = f"{SCORE_CHOICES_MAP[score]} ({SCORE_SYMBOLS[score]})"
        rows = {row["result name"]: row for row in df.to_dict("records")}
        assert rows["Result 1"]["overall study evaluation"] == expected
        assert rows["Result 3"]["overall study evaluation"] == expected
        # no evaluation for the study without a review
        assert rows["Result 2"]["overall study evaluation"] == ""
        assert df.columns.tolist().index("overall study evaluation") == (
            df.columns.tolist().index("study identifier") + 1
        )

        study_df = models.Result.heatmap_study_df(epi_data.assessment.id, published_only=False)
        assert "overall study evaluation" in study_df.columns
        study_rows = {row["study id"]: row for row in study_df.to_dict("records")}
        assert study_rows[epi_data.study.id]["overall study evaluation"] == expected
        assert study_rows[extra.empty.id]["overall study evaluation"] == ""

    def test_heatmap_study_df(self, epi_data, extra):
        df = models.Result.heatmap_study_df(epi_data.assessment.id, published_only=False)
        assert "overall study evaluation" not in df.columns
        rows = {row["study id"]: row for row in df.to_dict("records")}
        # non-epi studies are excluded; studies without data are retained
        assert set(rows) == {epi_data.study.id, extra.unpublished.id, extra.empty.id}

        row = rows[epi_data.study.id]
        assert row["study citation"] == "Foo et al. 2020"
        assert row["study design"] == "Cohort"
        assert row["study population source"] == "Registry"
        assert row["exposure name"] == "Exposure 1"
        # results without an exposure contribute an empty route
        assert row["exposure route"].split("|") == ["", "oral"]
        assert row["exposure measure"].split("|") == ["", "Urine"]
        assert row["exposure metric"].split("|") == ["", "Concentration"]
        assert row["system"] == "Cardiovascular"
        assert row["effect"] == "Blood pressure"
        assert row["effect subtype"] == "Systolic"

        assert rows[extra.unpublished.id]["exposure route"] == "inhalation|oral"
        assert rows[extra.unpublished.id]["exposure name"] == "Exposure 2"

        empty = rows[extra.empty.id]
        assert empty["study design"] == ""
        assert empty["exposure route"] == ""

    def test_heatmap_study_df_published_only(self, epi_data, extra):
        df = models.Result.heatmap_study_df(epi_data.assessment.id, published_only=True)
        assert df["study id"].tolist() == [epi_data.study.id, extra.empty.id]


@pytest.mark.django_db
class TestGroupResult:
    def test_get_assessment(self, epi_data):
        assert epi_data.group_results[0].get_assessment() == epi_data.assessment

    def test_intervals(self, epi_data):
        gr = epi_data.group_results[0]
        assert (gr.lower_bound_interval, gr.upper_bound_interval) == (0.5, 1.5)
        gr.lower_ci = gr.upper_ci = None
        gr.lower_range, gr.upper_range = 0.1, 9.0
        assert (gr.lower_bound_interval, gr.upper_bound_interval) == (0.1, 9.0)

    @pytest.mark.parametrize(
        ("qualifier", "p_value", "expected"),
        [
            (constants.PValueQualifier.EQ, 0.05, "0.05"),
            (constants.PValueQualifier.NS, 0.5, "0.5"),
            (constants.PValueQualifier.LT, 0.001, "<0.001"),
            (constants.PValueQualifier.GT, 0.1, ">0.1"),
            (constants.PValueQualifier.NONE, 0.1, "0.1"),
            (constants.PValueQualifier.LT, None, "<"),
            (constants.PValueQualifier.NS, None, "n.s."),
        ],
    )
    def test_p_value_text(self, qualifier, p_value, expected):
        gr = models.GroupResult(p_value_qualifier=qualifier, p_value=p_value)
        assert gr.p_value_text == expected

    @pytest.mark.parametrize(
        ("variance_type", "variance", "n", "expected"),
        [
            ("SD", 2.0, None, 2.0),
            ("SE", 2.0, 4, 4.0),
            ("SEM", 2.0, 9, 6.0),
            ("SE", None, 4, None),
            ("SE", 2.0, None, None),
            ("GSD", 2.0, 4, None),
            (None, 2.0, 4, None),
        ],
    )
    def test_stdev(self, variance_type, variance, n, expected):
        assert models.GroupResult.stdev(variance_type, variance, n) == expected

    def test_get_stdevs(self):
        rgs = [{"variance": 1.0, "n": 4}, {"variance": 3.0, "n": 16}]
        models.GroupResult.getStdevs("SEM", rgs)
        assert [rg["stdev"] for rg in rgs] == [2.0, 12.0]

    def test_confidence_intervals(self):
        def group(**kw):
            base = dict(
                lower_ci=None,
                upper_ci=None,
                n=100,
                lower_range=None,
                upper_range=None,
                estimate=10.0,
                variance=2.0,
            )
            return base | kw

        groups = [group(), group()]
        models.GroupResult.getConfidenceIntervals("SD", groups[:1])
        models.GroupResult.getConfidenceIntervals("SEM", groups[1:])
        # t(0.975, df=99) ~= 1.984
        assert groups[0]["ci_calc"] is True
        assert groups[0]["lower_ci"] == 9.6
        assert groups[0]["upper_ci"] == 10.4
        assert groups[1]["lower_ci"] == 6.03
        assert groups[1]["upper_ci"] == 13.97

        # n of 1 uses 1 degree of freedom
        single = [group(n=1)]
        models.GroupResult.getConfidenceIntervals("SD", single)
        assert (single[0]["lower_ci"], single[0]["upper_ci"]) == (-15.41, 35.41)

        # unknown variance type; intervals can't be calculated
        other = [group()]
        models.GroupResult.getConfidenceIntervals("GSD", other)
        assert other[0]["ci_calc"] is True
        assert other[0]["lower_ci"] is None
        assert other[0]["upper_ci"] is None

        # already has intervals, ranges, or is missing data; unchanged
        for kw in [
            dict(lower_ci=1.0),
            dict(upper_ci=1.0),
            dict(lower_range=1.0),
            dict(upper_range=1.0),
            dict(n=None),
            dict(estimate=None),
            dict(variance=None),
        ]:
            untouched = [group(**kw)]
            models.GroupResult.getConfidenceIntervals("SD", untouched)
            assert "ci_calc" not in untouched[0]

    @staticmethod
    def _rg(estimate, n, stdev=None, is_control=False):
        rg = {"group": {"isControl": is_control}, "n": n, "estimate": estimate}
        if stdev is not None:
            rg["stdev"] = stdev
        return rg

    def test_percent_control_empty(self):
        models.GroupResult.percentControl("mean", "SD", [])

    def test_percent_control_with_intervals(self):
        rgs = [
            self._rg(10.0, 20, 2.0, is_control=True),
            self._rg(15.0, 20, 3.0),
        ]
        models.GroupResult.percentControl("mean", "SD", rgs)
        assert rgs[0]["percentControlMean"] == 0
        assert rgs[1]["percentControlMean"] == pytest.approx(50.0)
        assert rgs[1]["percentControlLow"] < 50.0 < rgs[1]["percentControlHigh"]
        assert rgs[1]["percentControlLow"] == pytest.approx(31.41, abs=0.01)
        assert rgs[1]["percentControlHigh"] == pytest.approx(68.59, abs=0.01)

    def test_percent_control_defaults_to_first_group(self):
        rgs = [self._rg(10.0, 20), self._rg(5.0, 20)]
        models.GroupResult.percentControl("median", "SEM", rgs)
        assert rgs[0]["percentControlMean"] == 0
        assert rgs[1]["percentControlMean"] == pytest.approx(-50.0)
        # no standard deviations, so no interval
        assert rgs[1]["percentControlLow"] is None
        assert rgs[1]["percentControlHigh"] is None

    def test_percent_control_picks_control_group(self):
        rgs = [self._rg(5.0, 20), self._rg(10.0, 20, is_control=True)]
        models.GroupResult.percentControl("mean", "SD", rgs)
        assert rgs[0]["percentControlMean"] == pytest.approx(-50.0)
        assert rgs[1]["percentControlMean"] == 0

    @pytest.mark.parametrize(
        ("estimate_type", "variance_type", "control_estimate"),
        [
            ("geometric mean", "SD", 10.0),
            ("mean", "GSD", 10.0),
            ("mean", "SD", 0),
            ("mean", "SD", None),
        ],
    )
    def test_percent_control_not_calculated(self, estimate_type, variance_type, control_estimate):
        rgs = [self._rg(control_estimate, 20, 1.0, is_control=True), self._rg(15.0, 20, 1.0)]
        models.GroupResult.percentControl(estimate_type, variance_type, rgs)
        for rg in rgs:
            assert rg["percentControlMean"] is None
            assert rg["percentControlLow"] is None
            assert rg["percentControlHigh"] is None
