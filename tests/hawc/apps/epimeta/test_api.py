import pytest
from django.urls import reverse

from .data import build_epimeta_data

JSON = "?format=json"


@pytest.fixture
def unpublished(meta_data):
    """An unpublished meta-result in the same assessment as `meta_data`."""
    return build_epimeta_data(meta_data.assessment, published=False, short_citation="Baz et al.")


@pytest.mark.django_db
class TestEpiMetaAssessmentViewSet:
    def _url(self, assessment):
        return reverse("meta:api:assessment-export", args=(assessment.id,)) + JSON

    def test_export_permissions(self, meta_data, meta_roles, unpublished, make_client):
        url = self._url(meta_data.assessment)

        # private assessment; non-members cannot view
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(meta_roles.other, api=True).get(url).status_code == 403

        # members only see published content by default
        for user in (meta_roles.reviewer, meta_roles.team, meta_roles.pm):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            assert {row["study-short_citation"] for row in resp.json()} == {"Foo et al. 2020"}

    def test_export_unpublished(self, meta_data, meta_roles, unpublished, make_client):
        url = self._url(meta_data.assessment) + "&unpublished=true"

        # reviewers cannot request unpublished data
        assert make_client(meta_roles.reviewer, api=True).get(url).status_code == 403

        for user in (meta_roles.team, meta_roles.pm):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            names = {row["study-short_citation"] for row in resp.json()}
            assert names == {"Foo et al. 2020", "Baz et al."}

    def test_export_content(self, meta_data, meta_roles, make_client):
        resp = make_client(meta_roles.reviewer, api=True).get(self._url(meta_data.assessment))
        rows = {row["single_result-exposure_name"]: row for row in resp.json()}
        assert set(rows) == {"Single 1", "Single 2"}
        row = rows["Single 1"]
        assert row["meta_protocol-name"] == "Protocol 1"
        assert row["meta_result-label"] == "Result 1"
        assert row["meta_result-adjustment_factors"] == "Age"

    def test_export_other_assessment_excluded(self, meta_data, meta_roles, make_client):
        other = build_epimeta_data(short_citation="Other et al.")
        resp = make_client(meta_roles.admin, api=True).get(self._url(meta_data.assessment))
        assert {row["study-short_citation"] for row in resp.json()} == {"Foo et al. 2020"}
        resp = make_client(meta_roles.admin, api=True).get(self._url(other.assessment))
        assert {row["study-short_citation"] for row in resp.json()} == {"Other et al."}

    def test_export_invalid_query(self, meta_data, meta_roles, make_client):
        url = self._url(meta_data.assessment) + "&unpublished=maybe"
        assert make_client(meta_roles.pm, api=True).get(url).status_code == 400


@pytest.mark.django_db
class TestAssessmentObjectViewSets:
    @pytest.mark.parametrize(("basename", "attr"), [("protocol", "protocol"), ("result", "result")])
    def test_list_and_retrieve(self, meta_data, meta_roles, basename, attr, make_client):
        obj = getattr(meta_data, attr)
        other = build_epimeta_data()
        list_url = (
            reverse(f"meta:api:{basename}-list") + f"?assessment_id={meta_data.assessment.id}"
        )
        detail_url = reverse(f"meta:api:{basename}-detail", args=(obj.id,))

        # private assessment; non-members cannot view
        for url in (list_url, detail_url):
            assert make_client(api=True).get(url).status_code == 403
            assert make_client(meta_roles.other, api=True).get(url).status_code == 403

        # members can view, and only see the selected assessment
        for user in (meta_roles.reviewer, meta_roles.team, meta_roles.pm, meta_roles.admin):
            client = make_client(user, api=True)
            resp = client.get(list_url)
            assert resp.status_code == 200
            assert [item["id"] for item in resp.json()["results"]] == [obj.id]
            resp = client.get(detail_url)
            assert resp.status_code == 200
            assert resp.json()["id"] == obj.id

        # objects from other assessments are not accessible
        other_url = reverse(f"meta:api:{basename}-detail", args=(getattr(other, attr).id,))
        assert make_client(meta_roles.admin, api=True).get(other_url).status_code == 200
        assert make_client(meta_roles.pm, api=True).get(other_url).status_code == 403

    def test_protocol_detail(self, meta_data, meta_roles, make_client):
        url = reverse("meta:api:protocol-detail", args=(meta_data.protocol.id,))
        data = make_client(meta_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Protocol 1"
        assert data["protocol_type"] == "Meta-analysis"
        assert [r["id"] for r in data["results"]] == [meta_data.result.id]

    def test_result_detail(self, meta_data, meta_roles, make_client):
        url = reverse("meta:api:result-detail", args=(meta_data.result.id,))
        data = make_client(meta_roles.reviewer, api=True).get(url).json()
        assert data["label"] == "Result 1"
        assert data["estimateFormatted"] == "1.5 (1.1, 2.0)"
        assert data["protocol"]["id"] == meta_data.protocol.id
        assert len(data["single_results"]) == 2

    @pytest.mark.parametrize("basename", ["protocol", "result"])
    def test_read_only(self, meta_data, meta_roles, basename, make_client):
        obj = meta_data.protocol if basename == "protocol" else meta_data.result
        url = reverse(f"meta:api:{basename}-detail", args=(obj.id,))
        client = make_client(meta_roles.pm, api=True)
        assert client.delete(url).status_code == 405
        assert client.patch(url, {}, format="json").status_code == 405
