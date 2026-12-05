import pytest
from model_bakery import baker

from hawc.apps.invitro import autocomplete

from .data import build_invitro_data


def _results(response):
    assert response.status_code == 200
    return response.json()["results"]


@pytest.fixture
def other(iv_data):
    """In vitro data in a different assessment, which shares search terms."""
    return build_invitro_data()


@pytest.mark.django_db
class TestAutocompletes:
    @pytest.mark.parametrize(
        ("klass", "attr", "q"),
        [
            (autocomplete.IVChemicalAutocomplete, "chemical", "bisphenol"),
            (autocomplete.IVCellTypeAutocomplete, "cell_type", "hela"),
            (autocomplete.IVExperimentAutocomplete, "experiment", "experiment"),
            (autocomplete.IVEndpointAutocomplete, "endpoint", "viability"),
        ],
    )
    def test_filtered_by_assessment(self, iv_data, other, make_client, klass, attr, q):
        client = make_client()
        url = klass.url(q=q, **{klass.filter_fields[0]: iv_data.assessment.id})
        assert [r["id"] for r in _results(client.get(url))] == [str(getattr(iv_data, attr).id)]

        url = klass.url(q=q, **{klass.filter_fields[0]: other.assessment.id})
        assert [r["id"] for r in _results(client.get(url))] == [str(getattr(other, attr).id)]

    def test_no_match(self, iv_data, make_client):
        url = autocomplete.IVChemicalAutocomplete.url(q="no-match")
        assert _results(make_client().get(url)) == []

    def test_search_fields(self, iv_data, make_client):
        baker.make("invitro.IVChemical", study=iv_data.study, name="Other chemical")
        url = autocomplete.IVChemicalAutocomplete.url(q="other chem")
        assert [r["text"] for r in _results(make_client().get(url))] == ["Other chemical"]
