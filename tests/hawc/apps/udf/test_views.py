import json

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse, reverse_lazy
from model_bakery import baker
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.animal.models import AnimalGroup
from hawc.apps.assessment.models import Log
from hawc.apps.lit.models import ReferenceFilterTag
from hawc.apps.udf import models
from hawc.apps.udf.views import BindingViewSet

from .data import SCHEMA, build_udf_data


def form_data(**kw) -> dict:
    data = {
        "name": "My form",
        "description": "description",
        "schema": json.dumps(SCHEMA),
    }
    return data | kw


@pytest.mark.django_db
class TestUDFListView:
    url = reverse_lazy("udf:udf_list")

    def test_login_required(self, udf_data, make_client):
        resp = make_client().get(self.url)
        assert resp.status_code == 302
        assert resp.url.startswith(reverse("user:login"))

    def test_list(self, udf_data, udf_roles, make_client):
        published = baker.make(
            "udf.UserDefinedForm", schema=SCHEMA, creator=udf_roles.other, published=True
        )
        hidden = baker.make("udf.UserDefinedForm", schema=SCHEMA, creator=udf_roles.other)
        resp = make_client(udf_roles.creator).get(self.url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/udf_list.html")
        forms = list(resp.context["object_list"])
        assert set(forms) == {udf_data.form, published}
        assert hidden not in forms

    def test_context_can_edit(self, udf_data, udf_roles, make_client):
        published = baker.make(
            "udf.UserDefinedForm", schema=SCHEMA, creator=udf_roles.other, published=True
        )
        resp = make_client(udf_roles.creator).get(self.url)
        can_edit = {udf.id: udf.can_edit for udf in resp.context["object_list"]}
        assert can_edit == {udf_data.form.id: True, published.id: False}
        assert all(udf.form is not None for udf in resp.context["object_list"])

    def test_staff_sees_all(self, udf_data, udf_roles, make_client):
        hidden = baker.make("udf.UserDefinedForm", schema=SCHEMA, creator=udf_roles.other)
        resp = make_client(udf_roles.admin).get(self.url)
        assert set(resp.context["object_list"]) == {udf_data.form, hidden}

    def test_empty(self, udf_roles, make_client):
        assert make_client(udf_roles.other).get(self.url).status_code == 200


@pytest.mark.django_db
class TestUDFDetailView:
    def test_login_required(self, udf_data, make_client):
        url = reverse("udf:udf_detail", args=(udf_data.form.id,))
        assert make_client().get(url).status_code == 302

    def test_detail(self, udf_data, udf_roles, make_client):
        url = reverse("udf:udf_detail", args=(udf_data.form.id,))
        resp = make_client(udf_roles.creator).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/udf_detail.html")
        assert resp.context["object"] == udf_data.form
        assert set(resp.context["form"].fields) == {"field1", "field2"}

    def test_not_found(self, udf_roles, make_client):
        url = reverse("udf:udf_detail", args=(0,))
        assert make_client(udf_roles.creator).get(url).status_code == 404


@pytest.mark.django_db
class TestCreateUDFView:
    url = reverse_lazy("udf:udf_create")

    def test_login_required(self, make_client):
        assert make_client().get(self.url).status_code == 302

    def test_get(self, udf_roles, make_client):
        resp = make_client(udf_roles.pm).get(self.url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/udf_form.html")

    def test_post(self, udf_roles, make_client):
        resp = make_client(udf_roles.pm).post(self.url, data=form_data())
        assert resp.status_code == 302
        assert resp.url == reverse("udf:udf_list")
        obj = models.UserDefinedForm.objects.get(name="My form")
        assert obj.creator == udf_roles.pm
        assert obj.schema == SCHEMA
        assert Log.objects.filter(object_id=obj.id).exists()

    def test_post_invalid(self, udf_roles, make_client):
        resp = make_client(udf_roles.pm).post(self.url, data=form_data(schema="{}"))
        assert resp.status_code == 200
        assert "schema" in resp.context["form"].errors
        assert models.UserDefinedForm.objects.count() == 1  # only the existing form

    def test_post_duplicate_name(self, udf_data, udf_roles, make_client):
        resp = make_client(udf_roles.creator).post(self.url, data=form_data(name="demo form"))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors


@pytest.mark.django_db
class TestUpdateUDFView:
    def _url(self, udf_data):
        return reverse("udf:udf_update", args=(udf_data.form.id,))

    @pytest.mark.parametrize("role", ["creator", "editor", "admin"])
    def test_success(self, udf_data, udf_roles, role, make_client):
        client = make_client(getattr(udf_roles, role))
        assert client.get(self._url(udf_data)).status_code == 200
        resp = client.post(self._url(udf_data), data=form_data(name="Renamed"))
        assert resp.status_code == 302
        assert resp.url == reverse("udf:udf_list")
        udf_data.form.refresh_from_db()
        assert udf_data.form.name == "Renamed"
        assert udf_data.form.creator == udf_roles.creator

    @pytest.mark.parametrize("role", ["pm", "team", "other"])
    def test_denied(self, udf_data, udf_roles, role, make_client):
        client = make_client(getattr(udf_roles, role))
        assert client.get(self._url(udf_data)).status_code == 403
        assert client.post(self._url(udf_data), data=form_data(name="Renamed")).status_code == 403
        udf_data.form.refresh_from_db()
        assert udf_data.form.name == "demo form"

    def test_invalid(self, udf_data, udf_roles, make_client):
        resp = make_client(udf_roles.creator).post(self._url(udf_data), data=form_data(name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors


@pytest.mark.django_db
class TestSchemaPreview:
    url = reverse_lazy("udf:schema_preview")

    def test_login_required(self, make_client):
        resp = make_client(htmx=True).post(self.url, {"schema": json.dumps(SCHEMA)})
        assert resp.status_code == 302

    def test_htmx_required(self, udf_roles, make_client):
        resp = make_client(udf_roles.pm).post(self.url, {"schema": json.dumps(SCHEMA)})
        assert resp.status_code == 400

    def test_post_only(self, udf_roles, make_client):
        assert make_client(udf_roles.pm, htmx=True).get(self.url).status_code == 405

    def test_valid(self, udf_roles, make_client):
        resp = make_client(udf_roles.pm, htmx=True).post(self.url, {"schema": json.dumps(SCHEMA)})
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/schema_preview.html")
        assert resp.context["valid"] is True
        assert resp.context["modal_id"] == "schema-preview"
        assert set(resp.context["form"].fields) == {"field1", "field2"}

    @pytest.mark.parametrize("schema", ["{}", "not json", ""])
    def test_invalid(self, udf_roles, make_client, schema):
        resp = make_client(udf_roles.pm, htmx=True).post(self.url, {"schema": schema})
        assert resp.status_code == 200
        assert resp.context["valid"] is False


@pytest.mark.django_db
class TestUDFBindingList:
    def _url(self, udf_data):
        return reverse("udf:binding-list", args=(udf_data.assessment.id,))

    def test_get(self, udf_data, udf_roles, make_client):
        build_udf_data()  # in a different assessment
        resp = make_client(udf_roles.team).get(self._url(udf_data))
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/udfbinding_list.html")
        assert list(resp.context["object_list"]) == [udf_data.model_binding]
        (tag_binding,) = resp.context["tag_object_list"]
        assert tag_binding == udf_data.tag_binding
        assert tag_binding.tag_name == "Human Study"
        assert resp.context["tag_binding"] == "tag"
        assert resp.context["model_binding"] == "model"

    def test_empty(self, udf_data, udf_roles, make_client):
        udf_data.model_binding.delete()
        udf_data.tag_binding.delete()
        resp = make_client(udf_roles.team).get(self._url(udf_data))
        assert resp.status_code == 200
        assert list(resp.context["object_list"]) == []
        assert resp.context["tag_object_list"] == []


@pytest.fixture
def shared_form(udf_data):
    """Make the form available to everyone in the assessment, not only its creator."""
    udf_data.form.assessments.add(udf_data.assessment)


@pytest.mark.django_db
@pytest.mark.usefixtures("shared_form")
class TestModelBindingViewSet:
    def _create_url(self, udf_data):
        return reverse("udf:binding_create", args=(udf_data.assessment.id, "model"))

    def _url(self, binding, action):
        return reverse("udf:binding_htmx", args=("model", binding.id, action))

    def test_create(self, udf_data, udf_roles, make_client):
        client = make_client(udf_roles.team, htmx=True)
        url = self._create_url(udf_data)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/fragments/binding_edit_row.html")

        ct = ContentType.objects.get_for_model(AnimalGroup)
        data = {"model-new-form": udf_data.form.id, "model-new-content_type": ct.id}
        resp = client.post(url, data=data)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/fragments/udf_row.html")
        binding = resp.context["binding"]
        assert binding.content_type == ct
        assert binding.creator == udf_roles.team
        assert resp.context["udf"] == udf_data.form
        assert models.ModelBinding.objects.count() == 2

    def test_create_invalid(self, udf_data, udf_roles, make_client):
        client = make_client(udf_roles.team, htmx=True)
        data = {"model-new-form": udf_data.form.id, "model-new-content_type": ""}
        resp = client.post(self._create_url(udf_data), data=data)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/fragments/binding_edit_row.html")
        assert resp.context["form"].errors
        assert models.ModelBinding.objects.count() == 1

    def test_read(self, udf_data, udf_roles, make_client):
        resp = make_client(udf_roles.reviewer, htmx=True).get(
            self._url(udf_data.model_binding, "read")
        )
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/fragments/udf_row.html")
        assert resp.context["binding"] == udf_data.model_binding
        assert resp.context["udf"] == udf_data.form

    def test_update(self, udf_data, udf_roles, make_client):
        binding = udf_data.model_binding
        client = make_client(udf_roles.team, htmx=True)
        url = self._url(binding, "update")
        resp = client.get(url)
        assertTemplateUsed(resp, "udf/fragments/binding_edit_row.html")

        ct = ContentType.objects.get_for_model(AnimalGroup)
        data = {
            f"model-{binding.id}-form": udf_data.form.id,
            f"model-{binding.id}-content_type": ct.id,
        }
        resp = client.post(url, data=data)
        assertTemplateUsed(resp, "udf/fragments/udf_row.html")
        binding.refresh_from_db()
        assert binding.content_type == ct

    def test_update_invalid(self, udf_data, udf_roles, make_client):
        binding = udf_data.model_binding
        client = make_client(udf_roles.team, htmx=True)
        data = {f"model-{binding.id}-form": udf_data.form.id, f"model-{binding.id}-content_type": 0}
        resp = client.post(self._url(binding, "update"), data=data)
        assertTemplateUsed(resp, "udf/fragments/binding_edit_row.html")
        assert resp.context["form"].errors

    def test_delete(self, udf_data, udf_roles, make_client):
        binding = udf_data.model_binding
        client = make_client(udf_roles.team, htmx=True)
        url = self._url(binding, "delete")
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/fragments/binding_edit_row.html")
        assert "Are you sure you want to delete?" in resp.content.decode()
        assert client.post(url).status_code == 200
        assert not models.ModelBinding.objects.filter(id=binding.id).exists()


@pytest.mark.django_db
@pytest.mark.usefixtures("shared_form")
class TestTagBindingViewSet:
    def _create_url(self, udf_data):
        return reverse("udf:binding_create", args=(udf_data.assessment.id, "tag"))

    def _url(self, binding, action):
        return reverse("udf:binding_htmx", args=("tag", binding.id, action))

    @pytest.fixture
    def new_tag(self, udf_data):
        return ReferenceFilterTag.create_tag(udf_data.assessment.id, name="Animal Study")

    def test_create(self, udf_data, udf_roles, new_tag, make_client):
        client = make_client(udf_roles.team, htmx=True)
        url = self._create_url(udf_data)
        assert client.get(url).status_code == 200

        data = {"tag-new-form": udf_data.form.id, "tag-new-tag": new_tag.id}
        resp = client.post(url, data=data)
        assertTemplateUsed(resp, "udf/fragments/udf_row.html")
        binding = resp.context["binding"]
        assert binding.tag == new_tag
        assert binding.tag_name == "Animal Study"
        assert "Animal Study" in resp.content.decode()
        assert models.TagBinding.objects.count() == 2

    def test_create_invalid(self, udf_data, udf_roles, make_client):
        client = make_client(udf_roles.team, htmx=True)
        data = {"tag-new-form": udf_data.form.id, "tag-new-tag": udf_data.tag.id}  # duplicate
        resp = client.post(self._create_url(udf_data), data=data)
        assertTemplateUsed(resp, "udf/fragments/binding_edit_row.html")
        assert resp.context["form"].errors
        assert models.TagBinding.objects.count() == 1

    def test_read(self, udf_data, udf_roles, make_client):
        resp = make_client(udf_roles.reviewer, htmx=True).get(
            self._url(udf_data.tag_binding, "read")
        )
        assert resp.status_code == 200
        assertTemplateUsed(resp, "udf/fragments/udf_row.html")
        assert resp.context["binding"].tag_name == "Human Study"

    def test_update(self, udf_data, udf_roles, new_tag, make_client):
        binding = udf_data.tag_binding
        client = make_client(udf_roles.team, htmx=True)
        url = self._url(binding, "update")
        assertTemplateUsed(client.get(url), "udf/fragments/binding_edit_row.html")

        data = {f"tag-{binding.id}-form": udf_data.form.id, f"tag-{binding.id}-tag": new_tag.id}
        resp = client.post(url, data=data)
        assertTemplateUsed(resp, "udf/fragments/udf_row.html")
        assert resp.context["binding"].tag_name == "Animal Study"
        binding.refresh_from_db()
        assert binding.tag == new_tag

    def test_delete(self, udf_data, udf_roles, make_client):
        binding = udf_data.tag_binding
        client = make_client(udf_roles.team, htmx=True)
        url = self._url(binding, "delete")
        resp = client.get(url)
        assert "Are you sure you want to delete?" in resp.content.decode()
        assert client.post(url).status_code == 200
        assert not models.TagBinding.objects.filter(id=binding.id).exists()


@pytest.mark.django_db
class TestBindingViewSetErrors:
    def test_invalid_binding_type(self, udf_data, udf_roles, make_client):
        url = reverse("udf:binding_create", args=(udf_data.assessment.id, "nothing"))
        assert make_client(udf_roles.team, htmx=True).get(url).status_code == 400

    def test_htmx_required(self, udf_data, udf_roles, make_client):
        url = reverse("udf:binding_create", args=(udf_data.assessment.id, "tag"))
        assert make_client(udf_roles.team).get(url).status_code == 400

    def test_binding_not_found(self, udf_roles, make_client):
        url = reverse("udf:binding_htmx", args=("tag", 0, "read"))
        assert make_client(udf_roles.team, htmx=True).get(url).status_code == 404

    def test_other_binding_type_not_found(self, udf_data, udf_roles, make_client):
        # a model binding id is not a tag binding
        other = build_udf_data()
        url = reverse("udf:binding_htmx", args=("tag", other.tag_binding.id + 1000, "read"))
        assert make_client(udf_roles.admin, htmx=True).get(url).status_code == 404


@pytest.mark.django_db
class TestUDFModelFormMixin:
    """Study views, which use the model form and detail mixins to show and save UDF content."""

    def _url(self, udf_data):
        return reverse("study:update", args=(udf_data.study.id,))

    def _data(self, udf_data, **kw) -> dict:
        study = udf_data.study
        data = {
            "short_citation": study.short_citation,
            "full_citation": study.full_citation or "full citation",
            "published": "on",
            "coi_reported": 3,
        }
        return data | kw

    def test_get_includes_udf(self, udf_data, udf_roles, make_client):
        resp = make_client(udf_roles.team).get(self._url(udf_data))
        assert resp.status_code == 200
        assert "udf" in resp.context["form"].fields
        assert resp.context["form"].fields["udf"].initial == {"field1": "test", "field2": 123}

    def test_post_updates_content(self, udf_data, udf_roles, make_client):
        data = self._data(udf_data) | {
            f"udf-{k}": v for k, v in {"field1": "changed", "field2": "456"}.items()
        }
        resp = make_client(udf_roles.team).post(self._url(udf_data), data=data)
        assert resp.status_code == 302, (
            getattr(resp, "context", None) and resp.context["form"].errors
        )
        udf_data.model_content.refresh_from_db()
        assert udf_data.model_content.content == {"field1": "changed", "field2": 456}
        assert Log.objects.filter(
            assessment=udf_data.assessment, message__contains="Updated UDF data"
        ).exists()

    def test_detail_includes_udf_content(self, udf_data, udf_roles, make_client):
        resp = make_client(udf_roles.team).get(reverse("study:detail", args=(udf_data.study.id,)))
        assert resp.status_code == 200
        assert resp.context["udf_content"] == udf_data.model_content
        assert "Field1" in resp.content.decode()

    def test_detail_without_content(self, udf_data, udf_roles, make_client):
        udf_data.model_content.delete()
        resp = make_client(udf_roles.team).get(reverse("study:detail", args=(udf_data.study.id,)))
        assert resp.status_code == 200
        assert resp.context["udf_content"] is None


@pytest.mark.django_db
class TestBindingViewSetTagNames:
    @pytest.mark.parametrize("wrap", [list, lambda x: models.TagBinding.objects.filter(id=x[0].id)])
    def test_add_tag_names_multiple(self, udf_data, wrap):
        view = BindingViewSet()
        view.binding_type = "tag"
        bindings = wrap([udf_data.tag_binding])
        view.add_tag_names(bindings, udf_data.assessment.id)
        assert [binding.tag_name for binding in bindings] == ["Human Study"]

    def test_add_tag_names_ignored_for_model_bindings(self, udf_data):
        view = BindingViewSet()
        view.binding_type = "model"
        view.add_tag_names(udf_data.model_binding, udf_data.assessment.id)
        assert not hasattr(udf_data.model_binding, "tag_name")
