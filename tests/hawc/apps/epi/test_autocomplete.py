import pytest
from model_bakery import baker

from hawc.apps.epi import autocomplete


def _results(response):
    assert response.status_code == 200
    return response.json()["results"]


@pytest.mark.django_db
class TestAutocompletes:
    @pytest.mark.parametrize(
        ("cls", "attr", "q", "other_q"),
        [
            (autocomplete.CriteriaAutocomplete, "inclusion", "adu", "zzz"),
            (autocomplete.StudyPopulationAutocomplete, "study_population", "popu", "zzz"),
            (autocomplete.ExposureAutocomplete, "exposure", "expo", "zzz"),
            (autocomplete.OutcomeAutocomplete, "outcome", "outc", "zzz"),
            (autocomplete.AdjustmentFactorAutocomplete, "adjustment_factor", "age", "zzz"),
            (autocomplete.CountryAutocomplete, "country", "united", "zzz"),
        ],
    )
    def test_search(self, epi_data, make_client, cls, attr, q, other_q):
        obj = getattr(epi_data, attr)
        client = make_client()
        (result,) = _results(client.get(cls.url(q=q)))
        assert result["id"] == str(obj.id)
        assert _results(client.get(cls.url(q=other_q))) == []

    @pytest.mark.parametrize(
        ("cls", "attr", "filters"),
        [
            (autocomplete.CriteriaAutocomplete, "inclusion", {"assessment_id": "assessment.id"}),
            (
                autocomplete.StudyPopulationAutocomplete,
                "study_population",
                {"study_id": "study.id"},
            ),
            (
                autocomplete.StudyPopulationAutocomplete,
                "study_population",
                {"study__assessment_id": "assessment.id"},
            ),
            (
                autocomplete.ExposureAutocomplete,
                "exposure",
                {"study_population_id": "study_population.id"},
            ),
            (
                autocomplete.ExposureAutocomplete,
                "exposure",
                {"study_population__study__assessment_id": "assessment.id"},
            ),
            (
                autocomplete.OutcomeAutocomplete,
                "outcome",
                {"study_population_id": "study_population.id"},
            ),
            (
                autocomplete.OutcomeAutocomplete,
                "outcome",
                {"study_population__study__assessment_id": "assessment.id"},
            ),
            (
                autocomplete.AdjustmentFactorAutocomplete,
                "adjustment_factor",
                {"assessment_id": "assessment.id"},
            ),
            (
                autocomplete.CountryAutocomplete,
                "country",
                {"studypopulation__study__assessment_id": "assessment.id"},
            ),
        ],
    )
    def test_filters(self, epi_data, make_client, cls, attr, filters):
        def resolve(path):
            obj = epi_data
            for part in path.split("."):
                obj = getattr(obj, part)
            return obj

        obj = getattr(epi_data, attr)
        client = make_client()
        valid = {key: resolve(path) for key, path in filters.items()}
        assert str(obj.id) in [r["id"] for r in _results(client.get(cls.url(**valid)))]
        invalid = {key: value + 99999 for key, value in valid.items()}
        assert str(obj.id) not in [r["id"] for r in _results(client.get(cls.url(**invalid)))]

    def test_outcome_field(self, epi_data, make_client):
        baker.make(
            "epi.Outcome",
            assessment=epi_data.assessment,
            study_population=epi_data.study_population,
            name="Outcome 1",
        )
        url = autocomplete.OutcomeAutocomplete.url(field="name")
        assert [r["text"] for r in _results(make_client().get(url))] == ["Outcome 1"]
