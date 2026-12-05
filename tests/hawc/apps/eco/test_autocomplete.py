import pytest
from django.utils import timezone
from model_bakery import baker

from hawc.apps.eco import autocomplete, constants, models


def _results(response):
    assert response.status_code == 200
    return response.json()["results"]


@pytest.mark.django_db
class TestAutocompletes:
    def test_cause_filtered_by_assessment(self, eco_data, make_client):
        other = baker.make("eco.Cause", study__assessment=baker.make("assessment.Assessment"))
        client = make_client()
        url = autocomplete.CauseAutocomplete.url(study__assessment_id=eco_data.assessment.id)
        assert [r["id"] for r in _results(client.get(url))] == [str(eco_data.cause.id)]

        url = autocomplete.CauseAutocomplete.url(study__assessment_id=other.study.assessment_id)
        assert [r["id"] for r in _results(client.get(url))] == [str(other.id)]

    def test_effect_filtered_by_assessment(self, eco_data, make_client):
        baker.make("eco.Effect", study__assessment=baker.make("assessment.Assessment"))
        url = autocomplete.EffectAutocomplete.url(study__assessment_id=eco_data.assessment.id)
        results = _results(make_client().get(url))
        assert [r["id"] for r in results] == [str(eco_data.effect.id)]

    def test_state(self, eco_data, make_client):
        baker.make("eco.State", code="CA", name="California")
        client = make_client()
        url = autocomplete.StateAutocomplete.url(q="north")
        assert [r["text"] for r in _results(client.get(url))] == ["North Carolina"]
        url = autocomplete.StateAutocomplete.url(q="calif")
        assert {r["text"] for r in _results(client.get(url))} == {"California"}

    def test_ecoregion(self, eco_data, make_client):
        baker.make(
            "eco.Vocab",
            category=constants.VocabCategories.ECOREGION,
            value="Ecoregion Deprecated",
            deprecated_on=timezone.now(),
        )
        baker.make("eco.Vocab", category=constants.VocabCategories.HABITAT, value="Ecoregion Fake")
        url = autocomplete.EcoregionAutocomplete.url(q="Ecoregion")
        results = _results(make_client().get(url))
        assert [r["text"] for r in results] == ["Ecoregion A"]

    def test_nested_term(self, eco_terms, make_client):
        models.NestedTerm.objects.filter(pk=eco_terms.other.pk).update(deprecated_on=timezone.now())
        url = autocomplete.NestedTermAutocomplete.url(q="Child")
        results = _results(make_client().get(url))
        assert results == [
            {
                "id": str(eco_terms.child.id),
                "text": f"Parent > Child ({eco_terms.child.id})",
                "selected_text": f"Parent > Child ({eco_terms.child.id})",
            }
        ]
        # deprecated terms are not returned
        url = autocomplete.NestedTermAutocomplete.url(q="Other")
        assert _results(make_client().get(url)) == []
