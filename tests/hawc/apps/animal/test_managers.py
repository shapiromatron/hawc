import re

import pytest
from rest_framework.serializers import ValidationError

from hawc.apps.animal import models
from hawc.apps.assessment.models import Assessment

from ..vocab.data import build_ehv_terms


@pytest.mark.django_db
class TestEndpointManager:
    def test_bad_update_terms(self):
        terms = build_ehv_terms()
        name_id = terms.endpoint_name.id
        assessment = Assessment.objects.get(pk=1)
        bad_endpoint_id = 3
        valid_endpoint_id = 1
        # empty data
        data = []
        expected_error = "List of endpoints must be > 1"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)
        # missing id
        data = [{"name_term_id": name_id}]
        expected_error = "Expected endpoint keys are id and name_term_id"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)
        # non-unique ids
        data = [
            {"id": valid_endpoint_id, "name_term_id": name_id},
            {"id": valid_endpoint_id, "name_term_id": name_id},
        ]
        expected_error = "Endpoint ids must be unique"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)
        # bad id
        data = [{"id": -1, "name_term_id": name_id}]
        expected_error = "Invalid endpoint id(s) -1"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)
        # ids from different assessments
        data = [
            {"id": valid_endpoint_id, "name_term_id": name_id},
            {"id": bad_endpoint_id, "name_term_id": name_id},
        ]
        expected_error = "Endpoints must be from the same assessment"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)
        # missing name term
        data = [{"id": valid_endpoint_id}]
        expected_error = "Expected endpoint keys are id and name_term_id"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)
        # bad term id
        data = [{"id": valid_endpoint_id, "name_term_id": -1}]
        expected_error = "Invalid term id(s) -1"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)
        # wrong term type
        data = [{"id": valid_endpoint_id, "name_term_id": terms.system.id}]
        expected_error = f"Term id(s) {terms.system.id} are not type endpoint_name"
        with pytest.raises(ValidationError, match=re.escape(expected_error)):
            models.Endpoint.objects.update_terms(data, assessment)

    def _test_updated_terms(self, endpoint, terms):
        field_to_value = {
            "name_term_id": terms.endpoint_name.id,
            "effect_subtype_term_id": terms.effect_subtype.id,
            "effect_term_id": terms.effect.id,
            "organ_term_id": terms.organ.id,
            "system_term_id": terms.system.id,
            "name": "Fatty Acid Balance",
            "effect_subtype": "Clinical Chemistry",
            "effect": "Fatty Acids",
            "organ": "Serum",
            "system": "Cardiovascular",
        }
        for field in field_to_value:
            assert getattr(endpoint, field) == field_to_value[field]

    def test_valid_update_terms(self):
        terms = build_ehv_terms()
        assessment = Assessment.objects.get(pk=1)
        endpoint = models.Endpoint.objects.get(pk=1)
        assert endpoint.name_term_id is None
        data = [{"id": endpoint.id, "name_term_id": terms.endpoint_name.id}]
        updated_endpoints = models.Endpoint.objects.update_terms(data, assessment)
        assert len(updated_endpoints) == 1
        endpoint.refresh_from_db()
        self._test_updated_terms(endpoint, terms)
