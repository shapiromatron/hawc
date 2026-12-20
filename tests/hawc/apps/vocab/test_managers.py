import pytest
from model_bakery import baker

from hawc.apps.vocab.models import Term

from .data import build_ehv_terms

METHODS = [
    ("assessment_systems", "system", "endpoint_system_terms"),
    ("assessment_organs", "organ", "endpoint_organ_terms"),
    ("assessment_effects", "effect", "endpoint_effect_terms"),
    ("assessment_effect_subtypes", "effect_subtype", "endpoint_effect_subtype_terms"),
    ("assessment_endpoint_names", "endpoint_name", "endpoint_name_terms"),
]


def make_endpoint(terms=None, assessment=None):
    """An endpoint using each of the terms; in a new assessment unless one is provided."""
    assessment = assessment or baker.make("assessment.Assessment")
    study = baker.make("study.Study", assessment=assessment, bioassay=True)
    experiment = baker.make("animal.Experiment", study=study)
    animal_group = baker.make("animal.AnimalGroup", experiment=experiment)
    kw = {}
    if terms:
        kw = dict(
            system_term=terms.system,
            organ_term=terms.organ,
            effect_term=terms.effect,
            effect_subtype_term=terms.effect_subtype,
            name_term=terms.endpoint_name,
        )
    return baker.make("animal.Endpoint", assessment=assessment, animal_group=animal_group, **kw)


@pytest.mark.django_db
class TestTermManager:
    @pytest.mark.parametrize(("method", "attr", "related"), METHODS)
    def test_assessment_terms(self, method, attr, related):
        terms = build_ehv_terms()
        endpoint = make_endpoint(terms)
        other = make_endpoint(build_ehv_terms())

        qs = getattr(Term.objects, method)(endpoint.assessment_id)
        assert list(qs) == [getattr(terms, attr)]
        # endpoints are prefetched, and limited to the assessment
        assert [e.id for e in qs[0].endpoints] == [endpoint.id]

        qs = getattr(Term.objects, method)(other.assessment_id)
        assert [e.id for e in qs[0].endpoints] == [other.id]

    @pytest.mark.parametrize(("method", "attr", "related"), METHODS)
    def test_distinct(self, method, attr, related):
        terms = build_ehv_terms()
        first = make_endpoint(terms)
        second = make_endpoint(terms, assessment=first.assessment)
        qs = getattr(Term.objects, method)(first.assessment_id)
        assert list(qs) == [getattr(terms, attr)]
        assert {e.id for e in qs[0].endpoints} == {first.id, second.id}

    @pytest.mark.parametrize(("method", "attr", "related"), METHODS)
    def test_unused_terms_excluded(self, method, attr, related):
        build_ehv_terms()
        endpoint = make_endpoint()
        assert getattr(Term.objects, method)(endpoint.assessment_id).count() == 0
