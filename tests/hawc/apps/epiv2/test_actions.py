import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.epiv2 import constants
from hawc.apps.epiv2.actions.model_metadata import EpiV2Metadata


@pytest.mark.django_db
class TestEpiV2Metadata:
    def test_evaluate(self, epiv2_data):
        data = EpiV2Metadata().evaluate()
        assert set(data) == {
            "study",
            "design",
            "exposure",
            "exposure_level",
            "outcome",
            "data_extraction",
        }
        assert data["design"]["study_design"] == dict(constants.StudyDesign.choices)
        assert data["design"]["source"] == dict(constants.Source.choices)
        assert data["design"]["age_profile"] == dict(constants.AgeProfile.choices)
        assert data["design"]["sex"] == dict(constants.Sex.choices)
        assert data["design"]["countries"]["US"] == "United States"
        assert data["exposure"]["exposure_route"] == dict(constants.ExposureRoute.choices)
        assert data["exposure"]["measurement_type"] == dict(constants.MeasurementType.choices)
        assert data["exposure"]["biomonitoring_matrix"] == dict(
            constants.BiomonitoringMatrix.choices
        )
        assert data["exposure"]["biomonitoring_source"] == dict(
            constants.BiomonitoringSource.choices
        )
        assert data["exposure_level"]["variance_type"] == dict(constants.VarianceType.choices)
        assert data["exposure_level"]["ci_type"] == dict(constants.ConfidenceIntervalType.choices)
        assert data["outcome"]["system"] == dict(constants.HealthOutcomeSystem.choices)
        extraction = data["data_extraction"]
        assert extraction["effect_estimate_type"] == dict(constants.EffectEstimateType.choices)
        assert extraction["significant"] == dict(constants.Significant.choices)
        assert extraction["transforms"] == dict(constants.DataTransforms.choices)
        assert extraction["ci_type"] == dict(constants.ConfidenceIntervalType.choices)
        assert extraction["variance_type"] == dict(constants.VarianceType.choices)

    def test_countries_all_included(self, epiv2_data):
        baker.make("epi.Country", code="CA", name="Canada")
        data = EpiV2Metadata().evaluate()
        assert data["design"]["countries"]["CA"] == "Canada"

    def test_endpoint(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:api:metadata-list")
        # anyone may read metadata
        resp = make_client(api=True).get(url)
        assert resp.status_code == 200
        assert "design" in resp.json()
