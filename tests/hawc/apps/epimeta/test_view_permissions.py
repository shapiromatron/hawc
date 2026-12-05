import pytest
from django.urls import reverse

from hawc.apps.epimeta import models

from .test_views import create_result_data, protocol_data, update_result_data

EDITORS = ("admin", "pm", "team")
READ_ONLY = (None, "other", "reviewer")
NO_ACCESS = (None, "other")


def _user(roles, role):
    return getattr(roles, role) if role else None


@pytest.mark.django_db
class TestProtocolCreatePermissions:
    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:protocol_create", args=(meta_data.study.id,))
        client = make_client(_user(meta_roles, role))
        assert client.get(url).status_code == 200
        n = models.MetaProtocol.objects.count()
        assert client.post(url, data=protocol_data(meta_data)).status_code == 302
        assert models.MetaProtocol.objects.count() == n + 1

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:protocol_create", args=(meta_data.study.id,))
        client = make_client(_user(meta_roles, role))
        n = models.MetaProtocol.objects.count()
        assert client.get(url).status_code == 403
        assert client.post(url, data=protocol_data(meta_data)).status_code == 403
        assert models.MetaProtocol.objects.count() == n


@pytest.mark.django_db
class TestResultCreatePermissions:
    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        client = make_client(_user(meta_roles, role))
        assert client.get(url).status_code == 200
        n = models.MetaResult.objects.count()
        assert client.post(url, data=create_result_data(meta_data)).status_code == 302
        assert models.MetaResult.objects.count() == n + 1

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:result_create", args=(meta_data.protocol.id,))
        client = make_client(_user(meta_roles, role))
        n = models.MetaResult.objects.count()
        assert client.get(url).status_code == 403
        assert client.post(url, data=create_result_data(meta_data)).status_code == 403
        assert models.MetaResult.objects.count() == n


@pytest.mark.django_db
class TestCopyPermissions:
    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:result_copy", args=(meta_data.protocol.id,))
        client = make_client(_user(meta_roles, role))
        assert client.get(url).status_code == 200
        resp = client.post(url, data={"selector": meta_data.result.id})
        assert resp.status_code == 302

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:result_copy", args=(meta_data.protocol.id,))
        client = make_client(_user(meta_roles, role))
        assert client.get(url).status_code == 403
        resp = client.post(url, data={"selector": meta_data.result.id})
        assert resp.status_code == 403


@pytest.mark.django_db
class TestDetailPermissions:
    @pytest.fixture(params=["protocol", "result"])
    def url(self, request, meta_data):
        obj = getattr(meta_data, request.param)
        return reverse(f"meta:{request.param}_detail", args=(obj.id,))

    @pytest.mark.parametrize("role", [*EDITORS, "reviewer"])
    def test_success(self, meta_roles, role, url, make_client):
        assert make_client(_user(meta_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize("role", NO_ACCESS)
    def test_failure(self, meta_roles, role, url, make_client):
        assert make_client(_user(meta_roles, role)).get(url).status_code == 403


@pytest.mark.django_db
class TestListPermissions:
    @pytest.mark.parametrize("role", [*EDITORS, "reviewer"])
    def test_success(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:result_list", args=(meta_data.assessment.id,))
        assert make_client(_user(meta_roles, role)).get(url).status_code == 200

    @pytest.mark.parametrize("role", NO_ACCESS)
    def test_failure(self, meta_data, meta_roles, role, make_client):
        url = reverse("meta:result_list", args=(meta_data.assessment.id,))
        assert make_client(_user(meta_roles, role)).get(url).status_code == 403


@pytest.mark.django_db
class TestUpdatePermissions:
    @pytest.fixture(params=["protocol", "result"])
    def case(self, request, meta_data):
        if request.param == "protocol":
            return meta_data.protocol, protocol_data(meta_data, name="Updated")
        return meta_data.result, update_result_data(meta_data, label="Updated")

    def _url(self, obj):
        name = "protocol" if isinstance(obj, models.MetaProtocol) else "result"
        return reverse(f"meta:{name}_update", args=(obj.id,))

    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, meta_roles, role, case, make_client):
        obj, data = case
        client = make_client(_user(meta_roles, role))
        assert client.get(self._url(obj)).status_code == 200
        assert client.post(self._url(obj), data=data).status_code == 302
        obj.refresh_from_db()
        assert "Updated" in (getattr(obj, "name", None) or obj.label)

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, meta_roles, role, case, make_client):
        obj, data = case
        client = make_client(_user(meta_roles, role))
        assert client.get(self._url(obj)).status_code == 403
        assert client.post(self._url(obj), data=data).status_code == 403
        obj.refresh_from_db()
        assert "Updated" not in (getattr(obj, "name", None) or obj.label)


@pytest.mark.django_db
class TestDeletePermissions:
    @pytest.fixture(params=["protocol", "result"])
    def case(self, request, meta_data):
        model = models.MetaProtocol if request.param == "protocol" else models.MetaResult
        obj = getattr(meta_data, request.param)
        return model, obj, reverse(f"meta:{request.param}_delete", args=(obj.id,))

    @pytest.mark.parametrize("role", EDITORS)
    def test_success(self, meta_roles, role, case, make_client):
        model, obj, url = case
        client = make_client(_user(meta_roles, role))
        assert client.get(url).status_code == 200
        assert client.post(url).status_code == 302
        assert not model.objects.filter(id=obj.id).exists()

    @pytest.mark.parametrize("role", READ_ONLY)
    def test_failure(self, meta_roles, role, case, make_client):
        model, obj, url = case
        client = make_client(_user(meta_roles, role))
        assert client.get(url).status_code == 403
        assert client.post(url).status_code == 403
        assert model.objects.filter(id=obj.id).exists()
