import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.invitro import models
from hawc.apps.study.models import Study

from ..test_utils import check_details_of_last_log_entry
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


def generic_perm_tester(make_client, iv_roles, name: str, data: dict, study, update: dict) -> None:
    """
    Check that only users who can edit the study can write.

    Anonymous users, non-members and reviewers cannot create, update or delete. When the study is
    locked, team members cannot write either, but project managers still can.
    """
    outsiders = [make_client(user, api=True) for user in (None, iv_roles.other, iv_roles.reviewer)]
    list_url = reverse(f"invitro:api:{name}-list")
    for client in outsiders:
        assert client.post(list_url, data, format="json").status_code == 403

    team = make_client(iv_roles.team, api=True)
    obj = create(team, name, data)
    url = reverse(f"invitro:api:{name}-detail", args=(obj["id"],))
    for client in outsiders:
        assert client.patch(url, update, format="json").status_code == 403
        assert client.delete(url).status_code == 403

    Study.objects.filter(id=study.id).update(editable=False)
    assert team.post(list_url, data, format="json").status_code == 403
    assert team.patch(url, update, format="json").status_code == 403
    assert team.delete(url).status_code == 403
    pm = make_client(iv_roles.pm, api=True)
    assert pm.patch(url, update, format="json").status_code == 200


def check_fixed_parent(client, name: str, obj_id: int, field: str, other_id: int) -> None:
    """The parent of a record cannot be changed after creation."""
    url = reverse(f"invitro:api:{name}-detail", args=(obj_id,))
    response = client.patch(url, {field: other_id}, format="json")
    assert response.status_code == 400
    assert field in response.data


def other_study(iv_data) -> int:
    """Create another study in the same assessment, which the same users can edit."""
    return baker.make("study.Study", assessment=iv_data.assessment, in_vitro=True).id


def generic_crud_tester(client, name: str, model, data: dict, update: dict) -> None:
    """Create, update and delete an object, checking the audit log at each step."""
    response = client.post(reverse(f"invitro:api:{name}-list"), data, format="json")
    assert response.status_code == 201, response.data
    obj_id = response.json()["id"]
    check_details_of_last_log_entry(obj_id, "Created")

    url = reverse(f"invitro:api:{name}-detail", args=(obj_id,))
    response = client.patch(url, update, format="json")
    assert response.status_code == 200, response.data
    check_details_of_last_log_entry(obj_id, "Updated")
    obj = model.objects.get(id=obj_id)
    for key, value in update.items():
        assert getattr(obj, key) == value

    response = client.delete(url)
    assert response.status_code == 204
    check_details_of_last_log_entry(obj_id, "Deleted")
    assert not model.objects.filter(id=obj_id).exists()


def create(client, name: str, data: dict) -> dict:
    response = client.post(reverse(f"invitro:api:{name}-list"), data, format="json")
    assert response.status_code == 201, response.data
    return response.json()


def chemical_data(study_id: int) -> dict:
    return {
        "study": study_id,
        "name": "Glyphosate",
        "cas": "1071-83-6",
        "cas_notes": "reported",
        "source": "Sigma-Aldrich",
        "purity": "96%",
        "dilution_storage_notes": "dissolved in culture medium",
    }


def cell_type_data(study_id: int) -> dict:
    return {
        "study": study_id,
        "species": "Rat",
        "strain": "Sprague-Dawley",
        "sex": "m",
        "cell_type": "Sertoli",
        "culture_type": "pc",
        "tissue": "Testes",
        "source": "isolated from donor animals",
    }


def experiment_data(iv_data, study_id: int | None = None, cell_type_id: int | None = None) -> dict:
    return {
        "study": study_id or iv_data.study.id,
        "name": "Sertoli cell exposure",
        "cell_type": cell_type_id or iv_data.cell_type.id,
        "transfection": "not applicable",
        "serum": "10% FBS",
        "metabolic_activation": "nr",
        "has_vehicle_control": True,
        "vehicle_control": "medium",
        "dose_units": iv_data.dose_units.id,
    }


def endpoint_data(iv_data) -> dict:
    """A minimal endpoint payload for the experiment and chemical of `iv_data`."""
    return {
        "experiment": iv_data.experiment.id,
        "chemical": iv_data.chemical.id,
        "name": "Cell viability",
        "assay_type": "Trypan blue exclusion",
        "short_description": "cell viability (trypan blue)",
        "effect": "cell viability",
        "data_type": "C",
    }


@pytest.mark.django_db
class TestIVChemicalViewSet:
    def test_permissions(self, iv_data, iv_roles, make_client):
        data = chemical_data(iv_data.study.id)
        generic_perm_tester(
            make_client, iv_roles, "chemical", data, iv_data.study, {"purity": "99%"}
        )

    def test_bad_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        url = reverse("invitro:api:chemical-list")

        response = client.post(url, {}, format="json")
        assert response.status_code == 400
        assert set(response.data) == {
            "study",
            "name",
            "cas_notes",
            "source",
            "purity",
            "dilution_storage_notes",
        }

        # the study cannot change, even to another study the user can edit
        check_fixed_parent(client, "chemical", iv_data.chemical.id, "study", other_study(iv_data))

    def test_valid_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        data = chemical_data(iv_data.study.id)
        generic_crud_tester(client, "chemical", models.IVChemical, data, {"purity": "99%"})


@pytest.mark.django_db
class TestIVCellTypeViewSet:
    def test_permissions(self, iv_data, iv_roles, make_client):
        data = cell_type_data(iv_data.study.id)
        generic_perm_tester(
            make_client, iv_roles, "celltype", data, iv_data.study, {"strain": "Wistar"}
        )

    def test_bad_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        url = reverse("invitro:api:celltype-list")

        response = client.post(url, {}, format="json")
        assert response.status_code == 400
        assert set(response.data) == {
            "study",
            "species",
            "sex",
            "cell_type",
            "culture_type",
            "tissue",
            "source",
        }

        response = client.post(url, {**cell_type_data(iv_data.study.id), "sex": "x"}, format="json")
        assert response.status_code == 400
        assert "sex" in response.data

        # the study cannot change
        check_fixed_parent(client, "celltype", iv_data.cell_type.id, "study", other_study(iv_data))

    def test_valid_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        data = cell_type_data(iv_data.study.id)
        generic_crud_tester(client, "celltype", models.IVCellType, data, {"strain": "Wistar"})


@pytest.mark.django_db
class TestIVExperimentViewSet:
    def test_permissions(self, iv_data, iv_roles, make_client):
        data = experiment_data(iv_data)
        generic_perm_tester(
            make_client, iv_roles, "experiment", data, iv_data.study, {"serum": "5% FBS"}
        )

    def test_bad_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        url = reverse("invitro:api:experiment-list")

        response = client.post(url, {}, format="json")
        assert response.status_code == 400
        assert set(response.data) == {
            "study",
            "name",
            "cell_type",
            "transfection",
            "serum",
            "dose_units",
        }

        # the cell type must come from the experiment's study
        foreign_cell_type = create(client, "celltype", cell_type_data(other_study(iv_data)))
        response = client.post(
            url, experiment_data(iv_data, cell_type_id=foreign_cell_type["id"]), format="json"
        )
        assert response.status_code == 400
        assert "cell_type" in response.data

        # ... also when only the cell type changes on update
        detail_url = reverse("invitro:api:experiment-detail", args=(iv_data.experiment.id,))
        response = client.patch(detail_url, {"cell_type": foreign_cell_type["id"]}, format="json")
        assert response.status_code == 400
        assert "cell_type" in response.data

        # the study cannot change
        check_fixed_parent(
            client, "experiment", iv_data.experiment.id, "study", other_study(iv_data)
        )

    def test_valid_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        data = experiment_data(iv_data)
        generic_crud_tester(client, "experiment", models.IVExperiment, data, {"serum": "5% FBS"})


@pytest.mark.django_db
class TestIVEndpointViewSet:
    def test_permissions(self, iv_data, iv_roles, make_client):
        data = endpoint_data(iv_data)
        generic_perm_tester(
            make_client, iv_roles, "endpoint", data, iv_data.study, {"name": "Viability"}
        )

    def test_bad_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        url = reverse("invitro:api:endpoint-list")
        endpoint = endpoint_data(iv_data)

        response = client.post(url, {}, format="json")
        assert response.status_code == 400
        assert set(response.data) == {
            "experiment",
            "chemical",
            "name",
            "assay_type",
            "short_description",
            "effect",
        }

        # the chemical must come from the experiment's study
        foreign_chemical = create(client, "chemical", chemical_data(other_study(iv_data)))
        response = client.post(url, {**endpoint, "chemical": foreign_chemical["id"]}, format="json")
        assert response.status_code == 400
        assert "chemical" in response.data

        # the category must come from the experiment's assessment
        foreign_category = models.IVEndpointCategory.create_tag(
            baker.make("assessment.Assessment").id, name="other assessment"
        )
        response = client.post(url, {**endpoint, "category": foreign_category.id}, format="json")
        assert response.status_code == 400
        assert "category" in response.data

        # NOEL and LOEL index the submitted groups
        response = client.post(url, {**endpoint, "LOEL": 1, "groups": [{"dose": 0}]}, format="json")
        assert response.status_code == 400
        assert "LOEL" in response.data

        # additional fields must be standard JSON, which has no NaN or infinity
        for value in ("{", '{"x": NaN}', '{"x": 1e999}'):
            response = client.post(url, {**endpoint, "additional_fields": value}, format="json")
            assert response.status_code == 400
            assert "additional_fields" in response.data

        # dose group values are validated
        response = client.post(url, {**endpoint, "groups": [{"dose": -1}]}, format="json")
        assert response.status_code == 400
        assert "groups" in response.data

        # on update, NOEL and LOEL index the existing groups unless new ones are sent
        detail_url = reverse("invitro:api:endpoint-detail", args=(iv_data.endpoint.id,))
        response = client.patch(detail_url, {"NOEL": 3}, format="json")
        assert response.status_code == 400
        assert "NOEL" in response.data
        response = client.patch(detail_url, {"groups": [{"dose": 0}]}, format="json")
        assert response.status_code == 400
        assert "LOEL" in response.data

        # on update, supplied groups and benchmarks must be complete records
        response = client.patch(detail_url, {"groups": [{}]}, format="json")
        assert response.status_code == 400
        assert "dose" in response.data["groups"][0]
        response = client.patch(detail_url, {"benchmarks": [{"benchmark": "IC50"}]}, format="json")
        assert response.status_code == 400
        assert "value" in response.data["benchmarks"][0]

        # the experiment cannot change
        other_experiment = create(client, "experiment", experiment_data(iv_data))
        check_fixed_parent(
            client, "endpoint", iv_data.endpoint.id, "experiment", other_experiment["id"]
        )

    def test_valid_requests(self, iv_data, iv_roles, make_client):
        client = make_client(iv_roles.team, api=True)
        other_tag = baker.make("assessment.EffectTag", name="other-tag", slug="other-tag")
        data = {
            **endpoint_data(iv_data),
            "category": iv_data.category.id,
            "variance_type": 1,
            "response_units": "%",
            "observation_time": "24",
            "observation_time_units": 3,
            "NOEL": 1,
            "LOEL": 2,
            "additional_fields": '{"replicates": 3}',
            "effects": [iv_data.effect_tag.name],
            "groups": [
                {"dose": 0, "n": 3, "response": 100, "variance": 2},
                {"dose": 10, "n": 3, "response": 98, "variance": 3},
                {
                    "dose": 100,
                    "n": 3,
                    "response": 70,
                    "variance": 4,
                    "difference_control": "-",
                    "significant_control": "si",
                },
            ],
            "benchmarks": [{"benchmark": "IC50", "value": 150.0}],
        }

        # create
        endpoint = create(client, "endpoint", data)
        check_details_of_last_log_entry(endpoint["id"], "Created")
        assert [group["dose_group_id"] for group in endpoint["groups"]] == [0, 1, 2]
        instance = models.IVEndpoint.objects.get(id=endpoint["id"])
        assert instance.assessment_id == iv_data.assessment.id
        assert instance.category_id == iv_data.category.id
        assert list(instance.groups.values_list("dose_group_id", "dose")) == [
            (0, 0.0),
            (1, 10.0),
            (2, 100.0),
        ]
        assert list(instance.benchmarks.values_list("benchmark", "value")) == [("IC50", 150.0)]
        assert list(instance.effects.all()) == [iv_data.effect_tag]

        # the read serializer still serves the full record
        url = reverse("invitro:api:endpoint-detail", args=(endpoint["id"],))
        response = client.get(url)
        assert response.status_code == 200
        assert len(response.json()["groups"]) == 3

        # update without children leaves them unchanged
        response = client.patch(url, {"name": "Viability"}, format="json")
        assert response.status_code == 200, response.data
        check_details_of_last_log_entry(endpoint["id"], "Updated")
        assert instance.groups.count() == 3
        assert instance.benchmarks.count() == 1

        # resubmitting groups keeps their IDs, which visualizations refer to, and resets
        # fields left out
        group_ids = list(instance.groups.values_list("id", flat=True))
        groups = [{key: group[key] for key in ("dose", "n")} for group in data["groups"]]
        response = client.patch(url, {"groups": groups}, format="json")
        assert response.status_code == 200, response.data
        assert list(instance.groups.values_list("id", flat=True)) == group_ids
        assert list(instance.groups.values_list("response", flat=True)) == [None, None, None]

        # supplying children on update replaces them
        response = client.patch(
            url,
            {
                "NOEL": -999,
                "LOEL": 0,
                "groups": [{"dose": 5}],
                "benchmarks": [],
                "effects": [other_tag.name],
            },
            format="json",
        )
        assert response.status_code == 200, response.data
        assert list(instance.groups.values_list("id", "dose_group_id", "dose")) == [
            (group_ids[0], 0, 5.0)
        ]
        assert instance.benchmarks.count() == 0
        assert list(instance.effects.all()) == [other_tag]

        # delete removes the endpoint with its children
        response = client.delete(url)
        assert response.status_code == 204
        check_details_of_last_log_entry(endpoint["id"], "Deleted")
        assert not models.IVEndpoint.objects.filter(id=endpoint["id"]).exists()
        assert not models.IVEndpointGroup.objects.filter(endpoint_id=endpoint["id"]).exists()

    @pytest.mark.parametrize("value", ["Infinity", "-Infinity", "NaN"])
    @pytest.mark.parametrize(
        ("field", "record", "key"),
        [
            ("groups", {"dose": 0}, "dose"),
            ("groups", {"dose": 0}, "response"),
            ("groups", {"dose": 0}, "variance"),
            ("benchmarks", {"benchmark": "IC50"}, "value"),
        ],
    )
    def test_non_finite_numbers(self, iv_data, iv_roles, make_client, field, record, key, value):
        # these cannot be rendered as JSON, so saving one would make the endpoint unreadable
        client = make_client(iv_roles.team, api=True)
        data = {field: [{**record, key: value}], "NOEL": -999, "LOEL": -999}
        before = list(getattr(iv_data.endpoint, field).values())

        response = client.post(
            reverse("invitro:api:endpoint-list"), {**endpoint_data(iv_data), **data}, format="json"
        )
        assert response.status_code == 400
        assert key in response.data[field][0]

        url = reverse("invitro:api:endpoint-detail", args=(iv_data.endpoint.id,))
        response = client.patch(url, data, format="json")
        assert response.status_code == 400
        assert key in response.data[field][0]
        assert list(getattr(iv_data.endpoint, field).values()) == before
        assert client.get(url).status_code == 200

    def test_noel_uses_stored_positions(self, iv_data, iv_roles, make_client):
        # older data may have gaps or duplicates; here the positions are 0, 1, 1 and 4
        iv_data.endpoint.groups.filter(dose_group_id=2).update(dose_group_id=4)
        baker.make("invitro.IVEndpointGroup", endpoint=iv_data.endpoint, dose_group_id=1, dose=20)
        client = make_client(iv_roles.team, api=True)
        url = reverse("invitro:api:endpoint-detail", args=(iv_data.endpoint.id,))
        for value, status_code in ((2, 400), (3, 400), (4, 200)):
            response = client.patch(url, {"NOEL": value}, format="json")
            assert response.status_code == status_code

        # an invalid value already stored does not block unrelated updates
        models.IVEndpoint.objects.filter(id=iv_data.endpoint.id).update(NOEL=3)
        response = client.patch(url, {"name": "Viability"}, format="json")
        assert response.status_code == 200

    def test_duplicate_dose_group_ids(self, iv_data, iv_roles, make_client):
        # older data may hold two groups at the same position; replacing groups removes extras
        duplicate = baker.make(
            "invitro.IVEndpointGroup", endpoint=iv_data.endpoint, dose_group_id=1, dose=20
        )
        url = reverse("invitro:api:endpoint-detail", args=(iv_data.endpoint.id,))
        groups = [{"dose": 0}, {"dose": 10}, {"dose": 100}]
        response = make_client(iv_roles.team, api=True).patch(
            url, {"groups": groups}, format="json"
        )
        assert response.status_code == 200, response.data
        assert list(iv_data.endpoint.groups.values_list("id", flat=True)) == [
            group.id for group in iv_data.groups
        ]
        assert not models.IVEndpointGroup.objects.filter(id=duplicate.id).exists()
