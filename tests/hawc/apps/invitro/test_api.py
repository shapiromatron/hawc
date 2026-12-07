import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.invitro import models

from .data import build_invitro_data

JSON = "?format=json"


@pytest.fixture
def unpublished(iv_data):
    """An unpublished endpoint in the same assessment as `iv_data`."""
    return build_invitro_data(iv_data.assessment, published=False, short_citation="Bar et al.")


@pytest.mark.django_db
class TestIVAssessmentViewSet:
    def test_full_export_permissions(self, iv_data, iv_roles, unpublished, make_client):
        url = reverse("invitro:api:assessment-full-export", args=(iv_data.assessment.id,)) + JSON

        # private assessment; non-members cannot view
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(iv_roles.other, api=True).get(url).status_code == 403

        # members only see published content by default
        for user in (iv_roles.reviewer, iv_roles.team, iv_roles.pm):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            assert [row["study name"] for row in resp.json()] == ["Foo et al. 2020"]

    def test_full_export_unpublished(self, iv_data, iv_roles, unpublished, make_client):
        url = reverse("invitro:api:assessment-full-export", args=(iv_data.assessment.id,))
        url += JSON + "&unpublished=true"

        # reviewers cannot request unpublished data
        assert make_client(iv_roles.reviewer, api=True).get(url).status_code == 403

        for user in (iv_roles.team, iv_roles.pm):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            names = {row["study name"] for row in resp.json()}
            assert names == {"Foo et al. 2020", "Bar et al."}

    def test_full_export_content(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:api:assessment-full-export", args=(iv_data.assessment.id,)) + JSON
        (row,) = make_client(iv_roles.reviewer, api=True).get(url).json()
        assert row["IVEndpoint name"] == "Endpoint 1"
        assert row["chemical name"] == "Bisphenol A"
        assert row["number of doses"] == 2
        assert row["Benchmark Type 1"] == "IC50"

    def test_full_export_invalid_query(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:api:assessment-full-export", args=(iv_data.assessment.id,))
        resp = make_client(iv_roles.pm, api=True).get(url + JSON + "&unpublished=maybe")
        assert resp.status_code == 400


@pytest.mark.django_db
class TestAssessmentObjectViewSets:
    @pytest.mark.parametrize(
        ("basename", "attr"),
        [
            ("chemical", "chemical"),
            ("celltype", "cell_type"),
            ("experiment", "experiment"),
            ("endpoint", "endpoint"),
        ],
    )
    def test_list_and_retrieve(self, iv_data, iv_roles, basename, attr, make_client):
        obj = getattr(iv_data, attr)
        other = build_invitro_data()
        list_url = (
            reverse(f"invitro:api:{basename}-list") + f"?assessment_id={iv_data.assessment.id}"
        )
        detail_url = reverse(f"invitro:api:{basename}-detail", args=(obj.id,))

        # private assessment; non-members cannot view
        for url in (list_url, detail_url):
            assert make_client(api=True).get(url).status_code == 403
            assert make_client(iv_roles.other, api=True).get(url).status_code == 403

        # members can view, and only see the selected assessment
        for user in (iv_roles.reviewer, iv_roles.team, iv_roles.pm, iv_roles.admin):
            client = make_client(user, api=True)
            resp = client.get(list_url)
            assert resp.status_code == 200
            assert [item["id"] for item in resp.json()["results"]] == [obj.id]
            resp = client.get(detail_url)
            assert resp.status_code == 200
            assert resp.json()["id"] == obj.id

        # objects from other assessments are not accessible
        other_url = reverse(f"invitro:api:{basename}-detail", args=(getattr(other, attr).id,))
        assert make_client(iv_roles.admin, api=True).get(other_url).status_code == 200
        assert make_client(iv_roles.pm, api=True).get(other_url).status_code == 403

    def test_endpoint_detail(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:api:endpoint-detail", args=(iv_data.endpoint.id,))
        data = make_client(iv_roles.reviewer, api=True).get(url).json()
        assert data["name"] == "Endpoint 1"
        assert data["chemical"]["name"] == "Bisphenol A"
        assert len(data["groups"]) == 3

    def test_experiment_detail(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:api:experiment-detail", args=(iv_data.experiment.id,))
        data = make_client(iv_roles.reviewer, api=True).get(url).json()
        assert [endpoint["id"] for endpoint in data["endpoints"]] == [iv_data.endpoint.id]


@pytest.mark.django_db
class TestIVEndpointCategoryViewSet:
    def _list_url(self, assessment):
        return reverse("invitro:api:category-list") + f"?assessment_id={assessment.id}"

    def test_list(self, iv_data, iv_roles, make_client):
        url = self._list_url(iv_data.assessment)
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(iv_roles.other, api=True).get(url).status_code == 403

        resp = make_client(iv_roles.reviewer, api=True).get(url)
        assert resp.status_code == 200
        (root,) = resp.json()
        assert root["data"]["name"] == f"assessment-{iv_data.assessment.id}"
        assert [child["data"]["name"] for child in root["children"]] == ["Category 1"]

    def test_create(self, iv_data, iv_roles, make_client):
        url = self._list_url(iv_data.assessment)
        payload = {"name": "New category"}

        for user in (None, iv_roles.other, iv_roles.reviewer, iv_roles.team):
            assert make_client(user, api=True).post(url, payload, format="json").status_code == 403

        resp = make_client(iv_roles.pm, api=True).post(url, payload, format="json")
        assert resp.status_code == 201
        category = models.IVEndpointCategory.objects.get(id=resp.json()["id"])
        assert category.name == "New category"
        assert category.get_parent().name == f"assessment-{iv_data.assessment.id}"

    def test_create_child(self, iv_data, iv_roles, make_client):
        url = self._list_url(iv_data.assessment)
        payload = {"name": "Child", "parent": iv_data.category.id}
        resp = make_client(iv_roles.pm, api=True).post(url, payload, format="json")
        assert resp.status_code == 201
        category = models.IVEndpointCategory.objects.get(id=resp.json()["id"])
        assert category.get_parent().id == iv_data.category.id

    def test_update(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:api:category-detail", args=(iv_data.category.id,))
        payload = {"name": "Renamed"}
        for user in (None, iv_roles.other, iv_roles.reviewer):
            assert make_client(user, api=True).patch(url, payload, format="json").status_code == 403

        # team members can edit categories (but only project managers can create them)
        resp = make_client(iv_roles.team, api=True).patch(url, payload, format="json")
        assert resp.status_code == 200
        iv_data.category.refresh_from_db()
        assert iv_data.category.name == "Renamed"

    def test_delete(self, iv_data, iv_roles, make_client):
        url = reverse("invitro:api:category-detail", args=(iv_data.category.id,))
        for user in (None, iv_roles.other, iv_roles.reviewer):
            assert make_client(user, api=True).delete(url).status_code == 403

        assert make_client(iv_roles.team, api=True).delete(url).status_code == 204
        assert not models.IVEndpointCategory.objects.filter(id=iv_data.category.id).exists()

    def test_move(self, iv_data, iv_roles, make_client):
        second = models.IVEndpointCategory.create_tag(iv_data.assessment.id, name="Category 2")
        url = reverse("invitro:api:category-move", args=(second.id,))
        assert (
            make_client(iv_roles.reviewer, api=True).patch(url, {"newIndex": 0}).status_code == 403
        )

        resp = make_client(iv_roles.pm, api=True).patch(url, {"newIndex": 0}, format="json")
        assert resp.status_code == 200
        names = [c.name for c in models.IVEndpointCategory.get_assessment_qs(iv_data.assessment.id)]
        assert names == ["Category 2", "Category 1"]


@pytest.mark.django_db
class TestCleanupViewSets:
    @pytest.mark.parametrize(
        ("basename", "attr", "model"),
        [
            ("ivendpoint", "endpoint", models.IVEndpoint),
            ("ivchemical", "chemical", models.IVChemical),
        ],
    )
    def test_list_and_fields(self, iv_data, iv_roles, basename, attr, model, make_client):
        obj = getattr(iv_data, attr)
        list_url = reverse(f"invitro:api:{basename}-cleanup-list")
        query = f"?assessment_id={iv_data.assessment.id}"

        # team members or higher only
        assert make_client(api=True).get(list_url + query).status_code == 403
        assert make_client(iv_roles.reviewer, api=True).get(list_url + query).status_code == 403

        resp = make_client(iv_roles.team, api=True).get(list_url + query)
        assert resp.status_code == 200
        (row,) = resp.json()
        assert row["id"] == obj.id
        assert row["study_short_citation"] == "Foo et al. 2020"

        # other assessments are not included
        other = baker.make("assessment.Assessment")
        assert (
            make_client(iv_roles.admin, api=True).get(f"{list_url}?assessment_id={other.id}").json()
            == []
        )

        resp = make_client(iv_roles.team, api=True).get(
            reverse(f"invitro:api:{basename}-cleanup-fields") + query
        )
        assert resp.status_code == 200
        assert resp.json()["text_cleanup_fields"] == list(model.TEXT_CLEANUP_FIELDS)

    @pytest.mark.parametrize(
        ("basename", "attr", "model"),
        [
            ("ivendpoint", "endpoint", models.IVEndpoint),
            ("ivchemical", "chemical", models.IVChemical),
        ],
    )
    def test_bulk_update(self, iv_data, iv_roles, basename, attr, model, make_client):
        obj = getattr(iv_data, attr)
        url = reverse(f"invitro:api:{basename}-cleanup-list")
        url += f"?assessment_id={iv_data.assessment.id}&ids={obj.id}"
        headers = {"X-CUSTOM-BULK-OPERATION": "1"}

        resp = make_client(iv_roles.reviewer, api=True).patch(
            url, {"name": "nope"}, format="json", headers=headers
        )
        assert resp.status_code == 403

        resp = make_client(iv_roles.team, api=True).patch(
            url, {"name": "updated"}, format="json", headers=headers
        )
        assert resp.status_code == 204
        obj.refresh_from_db()
        assert obj.name == "updated"
