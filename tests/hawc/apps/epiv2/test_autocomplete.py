import pytest
from model_bakery import baker

from hawc.apps.epiv2 import autocomplete


def _results(response):
    assert response.status_code == 200
    return response.json()["results"]


@pytest.mark.django_db
class TestAutocompletes:
    def test_chemical_name(self, epiv2_data, make_client):
        baker.make("epiv2.Chemical", design=epiv2_data.design, name="PFOA")
        baker.make("epiv2.Chemical", design=epiv2_data.design, name="PFOA")  # duplicate text
        client = make_client()

        url = autocomplete.ChemicalAutocomplete.url(field="name")
        assert [r["text"] for r in _results(client.get(url))] == ["BPA", "PFOA"]

        url = autocomplete.ChemicalAutocomplete.url(field="name", q="pf")
        assert [r["text"] for r in _results(client.get(url))] == ["PFOA"]

    def test_chemical_search(self, epiv2_data, make_client):
        # without a field, the object is selected using its id and label
        url = autocomplete.ChemicalAutocomplete.url(q="bp")
        (result,) = _results(make_client().get(url))
        assert result["id"] == str(epiv2_data.chemical.id)

    def test_exposure_level_units(self, epiv2_data, make_client):
        baker.make("epiv2.ExposureLevel", design=epiv2_data.design, name="x", units="mg/kg")
        baker.make(
            "epiv2.ExposureLevel",
            design=epiv2_data.design,
            name="y",
            units="mg/kg",
            chemical=epiv2_data.chemical,
            exposure_measurement=epiv2_data.exposure,
        )
        url = autocomplete.ExposureLevelAutocomplete.url(field="units")
        assert [r["text"] for r in _results(make_client().get(url))] == ["mg/kg", "ng/mL"]

    @pytest.mark.parametrize(
        ("field", "q", "expected"),
        [
            ("endpoint", "", ["Systolic"]),
            ("effect", "blood", ["Blood pressure"]),
            ("effect", "nothing", []),
            ("effect_detail", "", [""]),
        ],
    )
    def test_outcome_fields(self, epiv2_data, make_client, field, q, expected):
        url = autocomplete.OutcomeAutocomplete.url(field=field, q=q)
        assert [r["text"] for r in _results(make_client().get(url))] == expected

    def test_outcome_endpoint_default_search(self, epiv2_data, make_client):
        url = autocomplete.OutcomeAutocomplete.url(q="syst")
        (result,) = _results(make_client().get(url))
        assert result["id"] == str(epiv2_data.outcome.id)

    def test_data_extraction_fields(self, epiv2_data, make_client):
        epiv2_data.data_extraction.confidence = "High"
        epiv2_data.data_extraction.units = "per unit"
        epiv2_data.data_extraction.save()
        client = make_client()
        url = autocomplete.DataExtractionAutocomplete.url(field="confidence")
        assert [r["text"] for r in _results(client.get(url))] == ["High"]
        url = autocomplete.DataExtractionAutocomplete.url(field="units", q="per")
        assert [r["text"] for r in _results(client.get(url))] == ["per unit"]
