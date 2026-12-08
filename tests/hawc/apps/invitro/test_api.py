import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from hawc.apps.invitro import models
from hawc.apps.study.models import Study

from ..test_utils import check_api_json_data, check_details_of_last_log_entry, get_client


@pytest.mark.django_db
class TestIVAssessmentViewSet:
    def test_permissions(self, db_keys):
        rev_client = APIClient()
        assert rev_client.login(username="reviewer@hawcproject.org", password="pw") is True
        anon_client = APIClient()

        urls = [
            reverse("invitro:api:assessment-full-export", args=(db_keys.assessment_working,)),
        ]
        for url in urls:
            assert anon_client.get(url).status_code == 403
            assert rev_client.get(url).status_code == 200

    def test_full_export(self, rewrite_data_files: bool, db_keys):
        fn = "api-invitro-assessment-full-export.json"
        url = (
            reverse("invitro:api:assessment-full-export", args=(db_keys.assessment_final,))
            + "?format=json"
        )

        client = APIClient()
        resp = client.get(url)
        assert resp.status_code == 200
        check_api_json_data(resp.json(), fn, rewrite_data_files)


def generic_perm_tester(name: str, data: dict, study_id: int, update: dict) -> None:
    """
    Check that only users who can edit the study can write.

    Reviewers and anonymous users cannot create, update or delete. When the study is locked,
    team members cannot write either, but project managers still can.
    """
    list_url = reverse(f"invitro:api:{name}-list")
    for client in (get_client("reviewer", api=True), get_client(api=True)):
        assert client.post(list_url, data, format="json").status_code == 403

    obj = create(get_client("team", api=True), name, data)
    url = reverse(f"invitro:api:{name}-detail", args=(obj["id"],))
    for client in (get_client("reviewer", api=True), get_client(api=True)):
        assert client.patch(url, update, format="json").status_code == 403
        assert client.delete(url).status_code == 403

    Study.objects.filter(id=study_id).update(editable=False)
    team = get_client("team", api=True)
    assert team.post(list_url, data, format="json").status_code == 403
    assert team.patch(url, update, format="json").status_code == 403
    assert team.delete(url).status_code == 403
    assert get_client("pm", api=True).patch(url, update, format="json").status_code == 200


def check_fixed_parent(client, name: str, obj_id: int, field: str, other_id: int) -> None:
    """The parent of a record cannot be changed after creation."""
    url = reverse(f"invitro:api:{name}-detail", args=(obj_id,))
    response = client.patch(url, {field: other_id}, format="json")
    assert response.status_code == 400
    assert field in response.data


def other_study(study_id: int) -> int:
    """Create another study in the same assessment, which the same users can edit."""
    study = Study.objects.get(id=study_id)
    study.id = study.pk = None
    study.save()
    return study.id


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


def experiment_data(study_id: int, cell_type_id: int) -> dict:
    return {
        "study": study_id,
        "name": "Sertoli cell exposure",
        "cell_type": cell_type_id,
        "transfection": "not applicable",
        "serum": "10% FBS",
        "metabolic_activation": "nr",
        "has_vehicle_control": True,
        "vehicle_control": "medium",
        "dose_units": 2,
    }


def endpoint_data(client, study_id: int) -> dict:
    """Create a chemical, cell type and experiment, and return a minimal endpoint payload."""
    chemical = create(client, "chemical", chemical_data(study_id))
    cell_type = create(client, "celltype", cell_type_data(study_id))
    experiment = create(client, "experiment", experiment_data(study_id, cell_type["id"]))
    return {
        "experiment": experiment["id"],
        "chemical": chemical["id"],
        "name": "Cell viability",
        "assay_type": "Trypan blue exclusion",
        "short_description": "cell viability (trypan blue)",
        "effect": "cell viability",
        "data_type": "C",
    }


@pytest.mark.django_db
class TestIVChemicalViewSet:
    def test_permissions(self, db_keys):
        study_id = db_keys.study_working
        generic_perm_tester("chemical", chemical_data(study_id), study_id, {"purity": "99%"})

    def test_bad_requests(self, db_keys):
        client = get_client("team", api=True)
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
        chemical = create(client, "chemical", chemical_data(db_keys.study_working))
        other_id = other_study(db_keys.study_working)
        check_fixed_parent(client, "chemical", chemical["id"], "study", other_id)

    def test_valid_requests(self, db_keys):
        client = get_client("team", api=True)
        data = chemical_data(db_keys.study_working)
        generic_crud_tester(client, "chemical", models.IVChemical, data, {"purity": "99%"})


@pytest.mark.django_db
class TestIVCellTypeViewSet:
    def test_permissions(self, db_keys):
        study_id = db_keys.study_working
        generic_perm_tester("celltype", cell_type_data(study_id), study_id, {"strain": "Wistar"})

    def test_bad_requests(self, db_keys):
        client = get_client("team", api=True)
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

        # the study cannot change
        cell_type = create(client, "celltype", cell_type_data(db_keys.study_working))
        other_id = other_study(db_keys.study_working)
        check_fixed_parent(client, "celltype", cell_type["id"], "study", other_id)

        response = client.post(
            url, {**cell_type_data(db_keys.study_working), "sex": "x"}, format="json"
        )
        assert response.status_code == 400
        assert "sex" in response.data

    def test_valid_requests(self, db_keys):
        client = get_client("team", api=True)
        data = cell_type_data(db_keys.study_working)
        generic_crud_tester(client, "celltype", models.IVCellType, data, {"strain": "Wistar"})


@pytest.mark.django_db
class TestIVExperimentViewSet:
    def test_permissions(self, db_keys):
        study_id = db_keys.study_working
        cell_type = create(get_client("team", api=True), "celltype", cell_type_data(study_id))
        data = experiment_data(study_id, cell_type["id"])
        generic_perm_tester("experiment", data, study_id, {"serum": "5% FBS"})

    def test_bad_requests(self, db_keys):
        client = get_client("team", api=True)
        url = reverse("invitro:api:experiment-list")
        study_id = db_keys.study_working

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
        foreign_cell_type = models.IVCellType.objects.exclude(study_id=study_id).first()
        response = client.post(url, experiment_data(study_id, foreign_cell_type.id), format="json")
        assert response.status_code == 400
        assert "cell_type" in response.data

        # ... also when only the cell type changes on update
        cell_type = create(client, "celltype", cell_type_data(study_id))
        experiment = create(client, "experiment", experiment_data(study_id, cell_type["id"]))
        response = client.patch(
            reverse("invitro:api:experiment-detail", args=(experiment["id"],)),
            {"cell_type": foreign_cell_type.id},
            format="json",
        )
        assert response.status_code == 400
        assert "cell_type" in response.data

        # the study cannot change
        check_fixed_parent(client, "experiment", experiment["id"], "study", other_study(study_id))

    def test_valid_requests(self, db_keys):
        client = get_client("team", api=True)
        study_id = db_keys.study_working
        cell_type = create(client, "celltype", cell_type_data(study_id))
        data = experiment_data(study_id, cell_type["id"])
        generic_crud_tester(client, "experiment", models.IVExperiment, data, {"serum": "5% FBS"})


@pytest.mark.django_db
class TestIVEndpointViewSet:
    def test_permissions(self, db_keys):
        study_id = db_keys.study_working
        data = endpoint_data(get_client("team", api=True), study_id)
        generic_perm_tester("endpoint", data, study_id, {"name": "Viability"})

    def test_bad_requests(self, db_keys):
        client = get_client("team", api=True)
        url = reverse("invitro:api:endpoint-list")
        study_id = db_keys.study_working
        endpoint = endpoint_data(client, study_id)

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
        foreign_chemical = models.IVChemical.objects.exclude(study_id=study_id).first()
        response = client.post(url, {**endpoint, "chemical": foreign_chemical.id}, format="json")
        assert response.status_code == 400
        assert "chemical" in response.data

        # the category must come from the experiment's assessment
        foreign_category = models.IVEndpointCategory.create_tag(
            db_keys.assessment_final, name="other assessment"
        )
        response = client.post(url, {**endpoint, "category": foreign_category.id}, format="json")
        assert response.status_code == 400
        assert "category" in response.data

        # NOEL and LOEL index the submitted groups
        response = client.post(url, {**endpoint, "LOEL": 1, "groups": [{"dose": 0}]}, format="json")
        assert response.status_code == 400
        assert "LOEL" in response.data

        # additional fields must be JSON
        response = client.post(url, {**endpoint, "additional_fields": "{"}, format="json")
        assert response.status_code == 400
        assert "additional_fields" in response.data

        # dose group values are validated
        response = client.post(url, {**endpoint, "groups": [{"dose": -1}]}, format="json")
        assert response.status_code == 400
        assert "groups" in response.data

        # on update, NOEL and LOEL index the existing groups unless new ones are sent
        created = create(client, "endpoint", {**endpoint, "groups": [{"dose": 0}, {"dose": 1}]})
        detail_url = reverse("invitro:api:endpoint-detail", args=(created["id"],))
        response = client.patch(detail_url, {"NOEL": 2}, format="json")
        assert response.status_code == 400
        assert "NOEL" in response.data
        response = client.patch(detail_url, {"groups": [{"dose": 0}], "LOEL": 1}, format="json")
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
        other_experiment = create(
            client,
            "experiment",
            experiment_data(
                study_id, models.IVExperiment.objects.get(id=endpoint["experiment"]).cell_type_id
            ),
        )
        check_fixed_parent(client, "endpoint", created["id"], "experiment", other_experiment["id"])

    def test_valid_requests(self, db_keys):
        client = get_client("team", api=True)
        study_id = db_keys.study_working
        category = models.IVEndpointCategory.create_tag(db_keys.assessment_working, name="cat")
        data = {
            **endpoint_data(client, study_id),
            "category": category.id,
            "variance_type": 1,
            "response_units": "%",
            "observation_time": "24",
            "observation_time_units": 3,
            "NOEL": 1,
            "LOEL": 2,
            "additional_fields": '{"replicates": 3}',
            "effects": ["tag1"],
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
        assert instance.assessment_id == db_keys.assessment_working
        assert instance.category_id == category.id
        assert list(instance.groups.values_list("dose_group_id", "dose")) == [
            (0, 0.0),
            (1, 10.0),
            (2, 100.0),
        ]
        assert list(instance.benchmarks.values_list("benchmark", "value")) == [("IC50", 150.0)]
        assert list(instance.effects.values_list("name", flat=True)) == ["tag1"]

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
                "effects": ["tag2"],
            },
            format="json",
        )
        assert response.status_code == 200, response.data
        assert list(instance.groups.values_list("id", "dose_group_id", "dose")) == [
            (group_ids[0], 0, 5.0)
        ]
        assert instance.benchmarks.count() == 0
        assert list(instance.effects.values_list("name", flat=True)) == ["tag2"]

        # delete removes the endpoint with its children
        response = client.delete(url)
        assert response.status_code == 204
        check_details_of_last_log_entry(endpoint["id"], "Deleted")
        assert not models.IVEndpoint.objects.filter(id=endpoint["id"]).exists()
        assert not models.IVEndpointGroup.objects.filter(endpoint_id=endpoint["id"]).exists()
