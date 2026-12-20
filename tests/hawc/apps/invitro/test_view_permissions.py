import pytest
from django.urls import reverse

from hawc.apps.invitro import models

from .test_views import (
    cell_type_data,
    chemical_data,
    endpoint_data,
    existing_group_data,
    experiment_data,
    management,
)

EDITORS = ("admin", "pm", "team")
READ_ONLY = (None, "other", "reviewer")
NO_ACCESS = (None, "other")


def _user(roles, role):
    return getattr(roles, role) if role else None


@pytest.mark.django_db
class TestCreatePermissions:
    @pytest.fixture(params=["experiment", "chemical", "celltype"])
    def case(self, request, iv_data):
        data = {
            "experiment": experiment_data(iv_data, name="Created"),
            "chemical": chemical_data(name="Created"),
            "celltype": cell_type_data(cell_type="Created"),
        }[request.param]
        model = {
            "experiment": models.IVExperiment,
            "chemical": models.IVChemical,
            "celltype": models.IVCellType,
        }[request.param]
        url = reverse(f"invitro:{request.param}_create", args=(iv_data.study.id,))
        return url, data, model

    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, iv_roles, role, case, make_client):
        url, data, model = case
        client = make_client(_user(iv_roles, role))
        assert client.get(url).status_code == 200
        n = model.objects.count()
        assert client.post(url, data=data).status_code == 302
        assert model.objects.count() == n + 1

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, iv_roles, role, case, make_client):
        url, data, model = case
        client = make_client(_user(iv_roles, role))
        n = model.objects.count()
        assert client.get(url).status_code == 403
        assert client.post(url, data=data).status_code == 403
        assert model.objects.count() == n


@pytest.mark.django_db
class TestEndpointCreatePermissions:
    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, iv_data, iv_roles, role, make_client):
        url = reverse("invitro:endpoint_create", args=(iv_data.experiment.id,))
        client = make_client(_user(iv_roles, role))
        assert client.get(url).status_code == 200
        n = models.IVEndpoint.objects.count()
        assert client.post(url, data=endpoint_data(iv_data)).status_code == 302
        assert models.IVEndpoint.objects.count() == n + 1

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, iv_data, iv_roles, role, make_client):
        url = reverse("invitro:endpoint_create", args=(iv_data.experiment.id,))
        client = make_client(_user(iv_roles, role))
        n = models.IVEndpoint.objects.count()
        assert client.get(url).status_code == 403
        assert client.post(url, data=endpoint_data(iv_data)).status_code == 403
        assert models.IVEndpoint.objects.count() == n


@pytest.mark.django_db
class TestDetailPermissions:
    @pytest.fixture(params=["experiment", "chemical", "celltype", "endpoint"])
    def url(self, request, iv_data):
        obj = {
            "experiment": iv_data.experiment,
            "chemical": iv_data.chemical,
            "celltype": iv_data.cell_type,
            "endpoint": iv_data.endpoint,
        }[request.param]
        return reverse(f"invitro:{request.param}_detail", args=(obj.id,))

    @pytest.mark.parametrize("role", [*EDITORS, "reviewer"])
    def test_success(self, iv_roles, role, url, make_client):
        assert make_client(_user(iv_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize("role", NO_ACCESS)
    def test_failure(self, iv_roles, role, url, make_client):
        assert make_client(_user(iv_roles, role)).get(url).status_code == 403


@pytest.mark.django_db
class TestUpdatePermissions:
    @pytest.fixture(params=["experiment", "chemical", "celltype", "endpoint"])
    def case(self, request, iv_data):
        obj, data = {
            "experiment": (iv_data.experiment, experiment_data(iv_data, name="Updated")),
            "chemical": (iv_data.chemical, chemical_data(name="Updated")),
            "celltype": (iv_data.cell_type, cell_type_data(cell_type="Updated")),
            "endpoint": (
                iv_data.endpoint,
                {
                    k: v
                    for k, v in endpoint_data(iv_data, name="Updated").items()
                    if not k.startswith("form-")
                }
                | existing_group_data(iv_data)
                | management("benchmarks", 0),
            ),
        }[request.param]
        return reverse(f"invitro:{request.param}_update", args=(obj.id,)), obj, data

    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, iv_roles, role, case, make_client):
        url, obj, data = case
        client = make_client(_user(iv_roles, role))
        assert client.get(url).status_code == 200
        before = str(obj)
        assert client.post(url, data=data).status_code == 302
        obj.refresh_from_db()
        assert str(obj) != before

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, iv_roles, role, case, make_client):
        url, obj, data = case
        client = make_client(_user(iv_roles, role))
        before = str(obj)
        assert client.get(url).status_code == 403
        assert client.post(url, data=data).status_code == 403
        obj.refresh_from_db()
        assert str(obj) == before


@pytest.mark.django_db
class TestDeletePermissions:
    @pytest.fixture(params=["experiment", "chemical", "celltype", "endpoint"])
    def case(self, request, iv_data):
        obj = {
            "experiment": iv_data.experiment,
            "chemical": iv_data.chemical,
            "celltype": iv_data.cell_type,
            "endpoint": iv_data.endpoint,
        }[request.param]
        return reverse(f"invitro:{request.param}_delete", args=(obj.id,)), obj

    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, iv_roles, role, case, make_client):
        url, obj = case
        client = make_client(_user(iv_roles, role))
        assert client.get(url).status_code == 200
        assert client.post(url).status_code == 302
        assert not type(obj).objects.filter(id=obj.id).exists()

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, iv_roles, role, case, make_client):
        url, obj = case
        client = make_client(_user(iv_roles, role))
        assert client.get(url).status_code == 403
        assert client.post(url).status_code == 403
        assert type(obj).objects.filter(id=obj.id).exists()


@pytest.mark.django_db
class TestEndpointCategoryUpdatePermissions:
    @pytest.mark.parametrize("role", ["admin", "pm"])
    def test_success(self, iv_data, iv_roles, role, make_client):
        url = reverse("invitro:endpointcategory_update", args=(iv_data.assessment.id,))
        assert make_client(_user(iv_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize("role", [None, "other", "reviewer", "team"])
    def test_failure(self, iv_data, iv_roles, role, make_client):
        url = reverse("invitro:endpointcategory_update", args=(iv_data.assessment.id,))
        assert make_client(_user(iv_roles, role)).get(url).status_code == 403


@pytest.mark.django_db
class TestEndpointListPermissions:
    @pytest.mark.parametrize("role", [*EDITORS, "reviewer"])
    def test_success(self, iv_data, iv_roles, role, make_client):
        url = reverse("invitro:endpoint_list", args=(iv_data.assessment.id,))
        assert make_client(_user(iv_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize("role", NO_ACCESS)
    def test_failure(self, iv_data, iv_roles, role, make_client):
        url = reverse("invitro:endpoint_list", args=(iv_data.assessment.id,))
        assert make_client(_user(iv_roles, role)).get(url).status_code == 403
