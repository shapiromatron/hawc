import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError
from django.urls import reverse
from model_bakery import baker

from hawc.apps.animal.models import Endpoint
from hawc.apps.common.dynamic_forms import DynamicForm
from hawc.apps.common.forms import DynamicFormField
from hawc.apps.study.models import Study
from hawc.apps.udf import models


@pytest.mark.django_db
class TestUserDefinedForm:
    def test_str_and_urls(self, udf_data):
        form = udf_data.form
        assert str(form) == "demo form"
        assert form.get_absolute_url() == reverse("udf:udf_detail", args=(form.id,))
        assert form.get_update_url() == reverse("udf:udf_update", args=(form.id,))

    def test_user_can_edit(self, udf_data):
        form = udf_data.form
        assert form.user_can_edit(udf_data.creator)
        assert form.user_can_edit(udf_data.editor)
        assert form.user_can_edit(baker.make("myuser.HAWCUser", is_staff=True))
        assert not form.user_can_edit(baker.make("myuser.HAWCUser"))

    def test_data_list(self, udf_data):
        assert udf_data.form.data_list({"field1": "abc", "field2": 5}) == [
            ("Field1", "abc"),
            ("Field2", 5),
        ]
        # empty values are skipped
        assert udf_data.form.data_list({"field1": "", "field2": None}) == []

    def test_validate_data(self, udf_data):
        udf_data.form.validate_data({"field1": "abc", "field2": 5})
        with pytest.raises(ValueError, match="field1"):
            udf_data.form.validate_data({"field2": 5})
        with pytest.raises(ValueError, match="field2"):
            udf_data.form.validate_data({"field1": "abc", "field2": "not a number"})

    def test_unique_name_per_creator(self, udf_data):
        # another user may reuse the name
        baker.make(
            "udf.UserDefinedForm",
            creator=baker.make("myuser.HAWCUser"),
            name="demo form",
            schema={},
        )
        with pytest.raises(IntegrityError):
            baker.make("udf.UserDefinedForm", creator=udf_data.creator, name="demo form", schema={})

    def test_ordering(self, udf_data):
        newer = baker.make("udf.UserDefinedForm", creator=udf_data.creator, name="newer", schema={})
        assert list(models.UserDefinedForm.objects.all()) == [newer, udf_data.form]


@pytest.mark.django_db
class TestModelBinding:
    def test_str_and_urls(self, udf_data):
        binding = udf_data.model_binding
        assert str(binding) == f"{udf_data.assessment} / study form"
        assert binding.get_assessment() == udf_data.assessment
        assert binding.get_update_url() == reverse(
            "udf:binding_htmx", args=("model", binding.id, "update")
        )
        assert binding.get_delete_url() == reverse(
            "udf:binding_htmx", args=("model", binding.id, "delete")
        )

    def test_get_binding(self, udf_data):
        assert models.ModelBinding.get_binding(udf_data.assessment, Study) == udf_data.model_binding
        assert models.ModelBinding.get_binding(udf_data.assessment, Endpoint) is None
        assert models.ModelBinding.get_binding(baker.make("assessment.Assessment"), Study) is None

    def test_form_field(self, udf_data):
        field = udf_data.model_binding.form_field(label="UDF")
        assert field.label == "UDF"
        assert isinstance(field, DynamicFormField)

    def test_form_field_no_schema_fields(self, udf_data):
        udf_data.form.schema = {"fields": []}
        udf_data.form.save()
        field = udf_data.model_binding.form_field()
        assert field.required is False
        assert field.widget.is_hidden

    def test_form_instance(self, udf_data):
        binding = udf_data.model_binding
        form = binding.form_instance()
        assert isinstance(form, DynamicForm)
        assert form.prefix == f"model-{binding.id}"
        assert set(form.fields) == {"field1", "field2"}
        assert binding.form_instance(prefix="custom").prefix == "custom"

    def test_unique_per_assessment_and_type(self, udf_data):
        with pytest.raises(IntegrityError):
            baker.make(
                "udf.ModelBinding",
                assessment=udf_data.assessment,
                content_type=udf_data.model_binding.content_type,
                form=udf_data.form,
                creator=udf_data.creator,
            )


@pytest.mark.django_db
class TestTagBinding:
    def test_str_and_urls(self, udf_data):
        binding = udf_data.tag_binding
        assert str(binding) == "demo form form bound to Human Study tag"
        assert binding.get_assessment() == udf_data.assessment
        assert binding.get_update_url() == reverse(
            "udf:binding_htmx", args=("tag", binding.id, "update")
        )
        assert binding.get_delete_url() == reverse(
            "udf:binding_htmx", args=("tag", binding.id, "delete")
        )

    def test_form_field(self, udf_data):
        field = udf_data.tag_binding.form_field("pre", label="UDF")
        assert field.label == "UDF"

    def test_form_field_no_schema_fields(self, udf_data):
        udf_data.form.schema = {"fields": []}
        udf_data.form.save()
        assert udf_data.tag_binding.form_field().widget.is_hidden

    def test_form_instance(self, udf_data):
        binding = udf_data.tag_binding
        form = binding.form_instance()
        assert form.prefix == f"tag-{binding.id}"
        assert binding.form_instance(prefix="custom").prefix == "custom"

    def test_get_form_html(self, udf_data):
        html = udf_data.tag_binding.get_form_html()
        tag_id = udf_data.tag.id
        assert f'name="{tag_id}-field1"' in html
        assert f'name="{tag_id}-field2"' in html

    def test_unique_per_assessment_and_tag(self, udf_data):
        with pytest.raises(IntegrityError):
            baker.make(
                "udf.TagBinding",
                assessment=udf_data.assessment,
                tag=udf_data.tag,
                form=udf_data.form,
                creator=udf_data.creator,
            )


@pytest.mark.django_db
class TestModelUDFContent:
    def test_get_content_as_list(self, udf_data):
        assert udf_data.model_content.get_content_as_list() == [("Field1", "test"), ("Field2", 123)]

    def test_get_instance(self, udf_data):
        content = models.ModelUDFContent.get_instance(udf_data.assessment.id, udf_data.study)
        assert content == udf_data.model_content

    def test_get_instance_missing(self, udf_data):
        other = baker.make("study.Study", assessment=udf_data.assessment)
        assert models.ModelUDFContent.get_instance(udf_data.assessment.id, other) is None
        other_assessment = baker.make("assessment.Assessment")
        assert models.ModelUDFContent.get_instance(other_assessment.id, udf_data.study) is None

    def test_get_instance_unsaved_object(self, udf_data):
        assert models.ModelUDFContent.get_instance(udf_data.assessment.id, Study()) is None

    def test_content_object(self, udf_data):
        assert udf_data.model_content.content_object == udf_data.study
        ct = ContentType.objects.get_for_model(Study)
        assert udf_data.model_content.content_type == ct

    def test_cascade_with_binding(self, udf_data):
        udf_data.model_binding.delete()
        assert models.ModelUDFContent.objects.count() == 0


@pytest.mark.django_db
class TestTagUDFContent:
    def test_get_content_as_list(self, udf_data):
        assert udf_data.tag_content.get_content_as_list() == [
            ("Field1", "testing"),
            ("Field2", 321),
        ]

    def test_cascade_with_binding(self, udf_data):
        udf_data.tag_binding.delete()
        assert models.TagUDFContent.objects.count() == 0

    def test_unique_per_reference_and_binding(self, udf_data):
        with pytest.raises(IntegrityError):
            baker.make(
                "udf.TagUDFContent",
                reference=udf_data.reference,
                tag_binding=udf_data.tag_binding,
            )
