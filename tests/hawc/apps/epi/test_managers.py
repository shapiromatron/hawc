from types import SimpleNamespace

import pytest
from model_bakery import baker

from hawc.apps.epi import constants, models


@pytest.fixture
def other(db):
    """A fully separate assessment with a minimal epi object graph."""
    assessment = baker.make("assessment.Assessment")
    study = baker.make("study.Study", assessment=assessment, epi=True, published=False)
    population = baker.make("epi.StudyPopulation", study=study, design=constants.Design.CO)
    country = baker.make("epi.Country", code="CA", name="Canada")
    population.countries.add(country)
    criteria = baker.make("epi.Criteria", assessment=assessment, description="Other criteria")
    baker.make(
        "epi.StudyPopulationCriteria",
        study_population=population,
        criteria=criteria,
        criteria_type=constants.CriteriaType.I,
    )
    exposure = baker.make("epi.Exposure", study_population=population)
    outcome = baker.make(
        "epi.Outcome",
        assessment=assessment,
        study_population=population,
        system="Respiratory",
        effect="Asthma",
    )
    comparison_set = baker.make(
        "epi.ComparisonSet", study_population=population, outcome=None, exposure=exposure
    )
    group = baker.make("epi.Group", comparison_set=comparison_set)
    description = baker.make("epi.GroupNumericalDescriptions", group=group)
    metric = baker.make("epi.ResultMetric", metric="Other metric")
    result = baker.make("epi.Result", outcome=outcome, comparison_set=comparison_set, metric=metric)
    factor = baker.make("epi.AdjustmentFactor", assessment=assessment, description="Other")
    result_factor = baker.make(
        "epi.ResultAdjustmentFactor", result=result, adjustment_factor=factor
    )
    group_result = baker.make("epi.GroupResult", result=result, group=group)
    return SimpleNamespace(**locals())


@pytest.mark.django_db
class TestAssessmentQuerysets:
    @pytest.mark.parametrize(
        ("model", "attr", "other_attr"),
        [
            (models.Criteria, "inclusion", "criteria"),
            (models.AdjustmentFactor, "adjustment_factor", "factor"),
            (models.StudyPopulation, "study_population", "population"),
            (models.Exposure, "exposure", "exposure"),
            (models.Outcome, "outcome", "outcome"),
            (models.ComparisonSet, "comparison_set", "comparison_set"),
            (models.Group, "group_1", "group"),
            (models.GroupNumericalDescriptions, "description", "description"),
            (models.Result, "result", "result"),
            (models.GroupResult, "group_results", "group_result"),
            (models.ResultAdjustmentFactor, "result_factor", "result_factor"),
        ],
    )
    def test_assessment_scoped(self, epi_data, other, model, attr, other_attr):
        expected = getattr(epi_data, attr)
        expected = expected if isinstance(expected, list) else [expected]
        scoped = model.objects.assessment_qs(epi_data.assessment.id)
        assert set(scoped) >= set(expected)
        assert getattr(other, other_attr) not in scoped
        assert getattr(other, other_attr) in model.objects.get_qs(other.assessment.id)
        # get_qs without an assessment is unfiltered
        assert getattr(other, other_attr) in model.objects.get_qs()
        assert set(scoped) == set(model.objects.get_qs(epi_data.assessment.id))

    def test_study_population_criteria(self, epi_data, other):
        scoped = models.StudyPopulationCriteria.objects.assessment_qs(epi_data.assessment.id)
        assert {obj.criteria for obj in scoped} == {
            epi_data.inclusion,
            epi_data.exclusion,
            epi_data.confounding,
        }

    def test_country_distinct(self, epi_data, other):
        # a country used in several study populations is only returned once
        baker.make("epi.StudyPopulation", study=epi_data.study).countries.add(epi_data.country)
        countries = models.Country.objects.assessment_qs(epi_data.assessment.id)
        assert list(countries) == [epi_data.country]
        assert list(models.Country.objects.assessment_qs(other.assessment.id)) == [other.country]

    def test_ethnicity_all(self, epi_data, other):
        extra = baker.make("epi.Ethnicity", name="Ethnicity 2")
        # not assessment specific
        scoped = models.Ethnicity.objects.assessment_qs(other.assessment.id)
        assert {epi_data.ethnicity, extra} <= set(scoped)

    def test_result_metric(self, epi_data, other):
        protocol = baker.make("epimeta.MetaProtocol", study__assessment=epi_data.assessment)
        meta_metric = baker.make("epi.ResultMetric", metric="Meta metric")
        baker.make("epimeta.MetaResult", protocol=protocol, metric=meta_metric)
        # used by both a result and a meta-result; still only returned once
        baker.make("epimeta.MetaResult", protocol=protocol, metric=epi_data.metric)
        scoped = models.ResultMetric.objects.assessment_qs(epi_data.assessment.id)
        assert sorted(m.metric for m in scoped) == ["Meta metric", "Odds Ratio (test)"]
        assert list(models.ResultMetric.objects.assessment_qs(other.assessment.id)) == [
            other.metric
        ]


@pytest.mark.django_db
class TestOutcomeLevelRelations:
    """Case-control study populations have comparison sets and groups on the outcome."""

    @pytest.fixture
    def case_control(self, epi_data):
        study_population = baker.make(
            "epi.StudyPopulation", study=epi_data.study, design=constants.Design.CC
        )
        outcome = baker.make(
            "epi.Outcome", assessment=epi_data.assessment, study_population=study_population
        )
        comparison_set = baker.make(
            "epi.ComparisonSet", outcome=outcome, study_population=None, exposure=None
        )
        group = baker.make("epi.Group", comparison_set=comparison_set)
        description = baker.make("epi.GroupNumericalDescriptions", group=group)
        return comparison_set, group, description

    def test_included_in_assessment(self, epi_data, other, case_control):
        comparison_set, group, description = case_control
        for model, obj in [
            (models.ComparisonSet, comparison_set),
            (models.Group, group),
            (models.GroupNumericalDescriptions, description),
        ]:
            assert obj in model.objects.assessment_qs(epi_data.assessment.id)
            assert obj not in model.objects.assessment_qs(other.assessment.id)

    def test_study_population_level_not_duplicated(self, epi_data, case_control):
        scoped = models.ComparisonSet.objects.assessment_qs(epi_data.assessment.id)
        assert list(scoped).count(epi_data.comparison_set) == 1


@pytest.mark.django_db
class TestOutcomeManager:
    def test_published(self, epi_data, other):
        assert list(models.Outcome.objects.published(epi_data.assessment.id)) == [epi_data.outcome]
        assert list(models.Outcome.objects.published(other.assessment.id)) == []
        # without an assessment, all published outcomes are returned
        published = models.Outcome.objects.published()
        assert epi_data.outcome in published
        assert other.outcome not in published

    def test_choices(self, epi_data, other):
        baker.make(
            "epi.Outcome",
            assessment=epi_data.assessment,
            study_population=epi_data.study_population,
            system="Cardiovascular",
            effect="",
        )
        baker.make(
            "epi.Outcome",
            assessment=epi_data.assessment,
            study_population=epi_data.study_population,
            system="Immune",
            effect="Allergy",
        )
        manager = models.Outcome.objects
        assert manager.get_system_choices(epi_data.assessment.id) == [
            ("Cardiovascular", "Cardiovascular"),
            ("Immune", "Immune"),
        ]
        # empty values are removed
        assert manager.get_effect_choices(epi_data.assessment.id) == [
            ("Allergy", "Allergy"),
            ("Blood pressure", "Blood pressure"),
        ]
        assert manager.get_effect_choices(other.assessment.id) == [("Asthma", "Asthma")]
