import pytest

from hawc.apps.epimeta import autocomplete

from .data import build_epimeta_data


def _results(response):
    assert response.status_code == 200
    return response.json()["results"]


@pytest.fixture
def other(meta_data):
    """Meta-analysis data in a different assessment, which shares search terms."""
    return build_epimeta_data()


@pytest.mark.django_db
class TestAutocompletes:
    @pytest.mark.parametrize(
        ("klass", "attr", "q"),
        [
            (autocomplete.MetaProtocolAutocomplete, "protocol", "protocol"),
            (autocomplete.MetaResultAutocomplete, "result", "result"),
        ],
    )
    def test_filtered_by_assessment(self, meta_data, other, make_client, klass, attr, q):
        client = make_client()
        url = klass.url(q=q, **{klass.filter_fields[-1]: meta_data.assessment.id})
        assert [r["id"] for r in _results(client.get(url))] == [str(getattr(meta_data, attr).id)]

        url = klass.url(q=q, **{klass.filter_fields[-1]: other.assessment.id})
        assert [r["id"] for r in _results(client.get(url))] == [str(getattr(other, attr).id)]

    def test_result_filtered_by_protocol(self, meta_data, other, make_client):
        url = autocomplete.MetaResultAutocomplete.url(q="result", protocol_id=meta_data.protocol.id)
        assert [r["id"] for r in _results(make_client().get(url))] == [str(meta_data.result.id)]

    def test_no_match(self, meta_data, make_client):
        url = autocomplete.MetaProtocolAutocomplete.url(q="no-match")
        assert _results(make_client().get(url)) == []
