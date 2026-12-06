import pytest
from model_bakery import baker

from hawc.apps.summary import autocomplete, constants


@pytest.mark.django_db
class TestVisualAutocomplete:
    def test_filtered_by_assessment(self, summary_data, make_visual, make_client):
        visual = make_visual(constants.VisualType.PRISMA, title="Alpha visual")
        baker.make("summary.Visual", assessment=baker.make("assessment.Assessment"), title="Alpha")
        client = make_client()

        url = autocomplete.VisualAutocomplete.url(assessment_id=summary_data.assessment.id)
        resp = client.get(url)
        assert resp.status_code == 200
        assert [r["id"] for r in resp.json()["results"]] == [str(visual.id)]

    def test_search(self, summary_data, make_visual, make_client):
        make_visual(constants.VisualType.PRISMA, title="Alpha visual")
        make_visual(constants.VisualType.PLOTLY, title="Beta visual")
        url = autocomplete.VisualAutocomplete.url(
            assessment_id=summary_data.assessment.id, q="beta"
        )
        results = make_client().get(url).json()["results"]
        assert [r["text"] for r in results] == ["Beta visual"]
