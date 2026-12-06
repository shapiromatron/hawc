import pytest
from model_bakery import baker

from hawc.apps.epi import constants
from hawc.apps.epi.actions.model_metadata import EpiAssessmentMetadata, get_all_model_objects


@pytest.mark.django_db
class TestEpiAssessmentMetadata:
    def test_evaluate(self, epi_data):
        data = EpiAssessmentMetadata(data={"assessment": epi_data.assessment}).evaluate()
        assert set(data) == {
            "study",
            "study_population",
            "outcome",
            "result",
            "group_result",
            "group",
            "group_numerical_descriptions",
            "exposure",
            "central_tendency",
        }
        assert "coi_reported" in data["study"]

        population = data["study_population"]
        assert population["design"] == dict(constants.Design.choices)
        assert population["countries"]["US"] == "United States"
        assert population["assessment_specific_criteria"] == {
            epi_data.inclusion.id: "Adult",
            epi_data.exclusion.id: "Pregnant",
            epi_data.confounding.id: "Smoking",
        }

        assert data["outcome"]["diagnostic"] == dict(constants.Diagnostic.choices)

        result = data["result"]
        assert result["dose_response"] == dict(constants.DoseResponse.choices)
        assert result["statistical_power"] == dict(constants.StatisticalPower.choices)
        assert result["estimate_type"] == dict(constants.EstimateType.choices)
        assert result["variance_type"] == dict(constants.VarianceType.choices)
        assert result["metrics"][epi_data.metric.id] == "Odds Ratio (test)"
        assert result["assessment_specific_adjustment_factors"] == {
            epi_data.adjustment_factor.id: "Age"
        }

        assert data["group_result"]["p_value_qualifier"] == dict(constants.PValueQualifier.choices)
        assert data["group_result"]["main_finding"] == dict(constants.MainFinding.choices)
        assert data["group"]["sex"] == dict(constants.Sex.choices)
        assert data["group"]["ethnicities"][epi_data.ethnicity.id] == "Ethnicity 1"
        descriptions = data["group_numerical_descriptions"]
        assert descriptions["mean_type"] == dict(constants.GroupMeanType.choices)
        assert descriptions["variance_type"] == dict(constants.GroupVarianceType.choices)
        assert descriptions["lower_type"] == dict(constants.LowerLimit.choices)
        assert descriptions["upper_type"] == dict(constants.UpperLimit.choices)
        assert data["exposure"]["dose_units"][epi_data.units.id] == "ng/mL"
        assert data["central_tendency"]["estimate_type"] == dict(constants.EstimateType.choices)
        assert data["central_tendency"]["variance_type"] == dict(constants.VarianceType.choices)

    def test_assessment_specific(self, epi_data):
        other = baker.make("assessment.Assessment")
        baker.make("epi.Criteria", assessment=other, description="Other criteria")
        baker.make("epi.AdjustmentFactor", assessment=other, description="Other factor")
        data = EpiAssessmentMetadata(data={"assessment": epi_data.assessment}).evaluate()
        assert (
            "Other criteria"
            not in data["study_population"]["assessment_specific_criteria"].values()
        )
        assert (
            "Other factor" not in data["result"]["assessment_specific_adjustment_factors"].values()
        )

    def test_get_all_model_objects(self, epi_data):
        baker.make("epi.Ethnicity", name="aardvark")
        names = list(get_all_model_objects(type(epi_data.ethnicity)).values())
        assert names == sorted(names, key=str.lower)
        assert (
            get_all_model_objects(type(epi_data.country), "name", "code")["US"] == "United States"
        )
