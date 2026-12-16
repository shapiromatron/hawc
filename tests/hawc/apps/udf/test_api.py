import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.udf import models

from .data import build_udf_data

JSON = "?format=json"


def _url(name: str, assessment) -> str:
    return reverse(f"udf:api:assessment-{name}", args=(assessment.id,))


@pytest.fixture
def other(udf_data):
    """UDF data in a different assessment."""
    return build_udf_data()


@pytest.mark.django_db
class TestExportPermissions:
    @pytest.mark.parametrize(
        "name",
        ["export-model-udfs", "export-tag-udfs", "export-model-bindings", "export-tag-bindings"],
    )
    def test_permissions(self, udf_data, udf_roles, name, make_client):
        url = _url(name, udf_data.assessment) + JSON
        # exports include data from unpublished studies, so reviewers cannot access them
        for user in (None, udf_roles.other, udf_roles.reviewer):
            assert make_client(user, api=True).get(url).status_code == 403
        for user in (udf_roles.team, udf_roles.pm, udf_roles.admin):
            assert make_client(user, api=True).get(url).status_code == 200


@pytest.mark.django_db
class TestExportModelUdfs:
    def test_export(self, udf_data, udf_roles, other, make_client):
        url = _url("export-model-udfs", udf_data.assessment) + JSON
        rows = make_client(udf_roles.team, api=True).get(url).json()
        assert len(rows) == 1
        assert rows[0]["object_id"] == udf_data.study.id
        assert rows[0]["content-field-field1"] == "test"

    def test_content_type_filter(self, udf_data, udf_roles, make_client):
        client = make_client(udf_roles.team, api=True)
        url = _url("export-model-udfs", udf_data.assessment) + JSON
        assert len(client.get(url + "&content_type=study.study").json()) == 1
        assert client.get(url + "&content_type=animal.endpoint").json() == []
        # an invalid filter is ignored
        assert len(client.get(url + "&content_type=study").json()) == 1


@pytest.mark.django_db
class TestExportTagUdfs:
    def test_export(self, udf_data, udf_roles, other, make_client):
        url = _url("export-tag-udfs", udf_data.assessment) + JSON
        rows = make_client(udf_roles.team, api=True).get(url).json()
        assert len(rows) == 1
        assert rows[0]["reference"] == udf_data.reference.id
        assert rows[0]["content-field-field2"] == 321

    def test_tag_filter(self, udf_data, udf_roles, make_client):
        client = make_client(udf_roles.team, api=True)
        url = _url("export-tag-udfs", udf_data.assessment) + JSON
        assert len(client.get(url + f"&tag={udf_data.tag.id}").json()) == 1
        assert client.get(url + "&tag=999999").json() == []
        assert len(client.get(url + "&tag=text").json()) == 1  # invalid ids are ignored

    def test_consensus_only_by_default(self, udf_data, udf_roles, make_client):
        # content on a reference without the bound tag is excluded unless all is requested
        udf_data.reference.tags.clear()
        client = make_client(udf_roles.team, api=True)
        url = _url("export-tag-udfs", udf_data.assessment) + JSON
        assert client.get(url).json() == []
        assert len(client.get(url + "&all=true").json()) == 1

    def test_no_bindings(self, udf_roles, make_client):
        assessment = baker.make("assessment.Assessment")
        assessment.team_members.add(udf_roles.team)
        url = _url("export-tag-udfs", assessment) + JSON
        assert make_client(udf_roles.team, api=True).get(url).json() == []


@pytest.mark.django_db
class TestExportBindings:
    def test_model_bindings(self, udf_data, udf_roles, other, make_client):
        url = _url("export-model-bindings", udf_data.assessment) + JSON
        (row,) = make_client(udf_roles.team, api=True).get(url).json()
        assert row["content_type-model"] == "study"
        assert row["model_binding-form_id"] == udf_data.form.id
        assert row["model_binding-assessment"] == udf_data.assessment.id

    def test_tag_bindings(self, udf_data, udf_roles, other, make_client):
        url = _url("export-tag-bindings", udf_data.assessment) + JSON
        (row,) = make_client(udf_roles.team, api=True).get(url).json()
        assert row["tag_binding-tag"] == udf_data.tag.id
        assert row["tag_binding-form_id"] == udf_data.form.id


@pytest.mark.django_db
class TestTagContent:
    def _payload(self, udf_data, **kw):
        data = {
            "tag_binding": udf_data.tag_binding.id,
            "reference": udf_data.reference.id,
            "content": {"field1": "updated", "field2": 5},
        }
        return data | kw

    def test_permissions(self, udf_data, udf_roles, make_client):
        url = _url("tag-content", udf_data.assessment)
        payload = self._payload(udf_data)
        for user in (None, udf_roles.other, udf_roles.reviewer):
            assert make_client(user, api=True).post(url, payload, format="json").status_code == 403
        for user in (udf_roles.team, udf_roles.pm, udf_roles.admin):
            assert make_client(user, api=True).post(url, payload, format="json").status_code == 200

    def test_update_existing(self, udf_data, udf_roles, make_client):
        url = _url("tag-content", udf_data.assessment)
        resp = make_client(udf_roles.team, api=True).post(
            url, self._payload(udf_data), format="json"
        )
        assert resp.json() == {
            "id": udf_data.tag_content.id,
            "reference": udf_data.reference.id,
            "tag_binding": udf_data.tag_binding.id,
            "content": {"field1": "updated", "field2": 5},
        }
        assert models.TagUDFContent.objects.count() == 1

    def test_create_new(self, udf_data, udf_roles, make_client):
        reference = baker.make("lit.Reference", assessment=udf_data.assessment)
        url = _url("tag-content", udf_data.assessment)
        payload = self._payload(udf_data, reference=reference.id)
        resp = make_client(udf_roles.team, api=True).post(url, payload, format="json")
        assert resp.status_code == 200
        assert resp.json()["id"] != udf_data.tag_content.id
        assert models.TagUDFContent.objects.count() == 2

    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            ({"tag_binding": 999999}, "Tag binding not found"),
            ({"reference": 999999}, "Reference not found"),
            ({"content": {}}, "field1"),
        ],
    )
    def test_invalid(self, udf_data, udf_roles, overrides, message, make_client):
        url = _url("tag-content", udf_data.assessment)
        payload = self._payload(udf_data, **overrides)
        resp = make_client(udf_roles.team, api=True).post(url, payload, format="json")
        assert resp.status_code == 400
        assert message in str(resp.json())
        assert models.TagUDFContent.objects.count() == 1

    def test_other_assessment_binding(self, udf_data, udf_roles, other, make_client):
        url = _url("tag-content", udf_data.assessment)
        payload = self._payload(udf_data, tag_binding=other.tag_binding.id)
        resp = make_client(udf_roles.team, api=True).post(url, payload, format="json")
        assert resp.status_code == 400


@pytest.mark.django_db
class TestModelContent:
    def _payload(self, udf_data, **kw):
        data = {
            "content_type": "study.study",
            "object_id": udf_data.study.id,
            "content": {"field1": "updated", "field2": 5},
        }
        return data | kw

    def test_permissions(self, udf_data, udf_roles, make_client):
        url = _url("model-content", udf_data.assessment)
        payload = self._payload(udf_data)
        for user in (None, udf_roles.other, udf_roles.reviewer):
            assert make_client(user, api=True).post(url, payload, format="json").status_code == 403
        for user in (udf_roles.team, udf_roles.pm, udf_roles.admin):
            assert make_client(user, api=True).post(url, payload, format="json").status_code == 200

    def test_update_existing(self, udf_data, udf_roles, make_client):
        url = _url("model-content", udf_data.assessment)
        resp = make_client(udf_roles.team, api=True).post(
            url, self._payload(udf_data), format="json"
        )
        assert resp.json() == {
            "id": udf_data.model_content.id,
            "content_type": "study.study",
            "object_id": udf_data.study.id,
            "model_binding": udf_data.model_binding.id,
            "content": {"field1": "updated", "field2": 5},
        }
        assert models.ModelUDFContent.objects.count() == 1

    def test_create_new(self, udf_data, udf_roles, make_client):
        study = baker.make("study.Study", assessment=udf_data.assessment)
        url = _url("model-content", udf_data.assessment)
        payload = self._payload(udf_data, object_id=study.id)
        resp = make_client(udf_roles.team, api=True).post(url, payload, format="json")
        assert resp.status_code == 200
        assert models.ModelUDFContent.objects.count() == 2

    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            ({"content_type": "study"}, "app_label"),
            ({"content_type": "study.nothing"}, "Content type not found"),
            ({"object_id": 999999}, "Object not found"),
            ({"content_type": "animal.endpoint", "object_id": 1}, "Object not found"),
            ({"content": {}}, "field1"),
        ],
    )
    def test_invalid(self, udf_data, udf_roles, overrides, message, make_client):
        url = _url("model-content", udf_data.assessment)
        payload = self._payload(udf_data, **overrides)
        resp = make_client(udf_roles.team, api=True).post(url, payload, format="json")
        assert resp.status_code == 400
        assert message in str(resp.json())

    def test_no_binding(self, udf_data, udf_roles, make_client):
        udf_data.model_binding.delete()
        url = _url("model-content", udf_data.assessment)
        resp = make_client(udf_roles.team, api=True).post(
            url, self._payload(udf_data), format="json"
        )
        assert resp.status_code == 400
        assert "Model binding not found" in str(resp.json())

    def test_other_assessment_object(self, udf_data, udf_roles, other, make_client):
        url = _url("model-content", udf_data.assessment)
        payload = self._payload(udf_data, object_id=other.study.id)
        resp = make_client(udf_roles.team, api=True).post(url, payload, format="json")
        assert resp.status_code == 400
        assert "Object not found" in str(resp.json())
