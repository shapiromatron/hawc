import json

import pytest
import reversion
from django.contrib.contenttypes.models import ContentType
from model_bakery import baker

from hawc.apps.animal.models import Endpoint
from hawc.apps.assessment.models import Log
from hawc.apps.common.forms import DynamicFormField
from hawc.apps.lit.models import ReferenceFilterTag
from hawc.apps.udf import forms, models

from .data import SCHEMA


@pytest.mark.django_db
class TestUDFForm:
    @pytest.fixture
    def data(self):
        return {
            "name": "My form",
            "description": "description",
            "schema": json.dumps(SCHEMA),
            "published": False,
        }

    def test_create_sets_creator(self, udf_roles, data):
        form = forms.UDFForm(data, user=udf_roles.pm)
        assert form.is_valid(), form.errors
        with reversion.create_revision():
            instance = form.save()
        assert instance.creator == udf_roles.pm
        assert instance.schema == SCHEMA

    def test_create_logs(self, udf_roles, data):
        form = forms.UDFForm(data, user=udf_roles.pm)
        assert form.is_valid()
        with reversion.create_revision():
            instance = form.save()
        log = Log.objects.get(object_id=instance.id)
        assert log.user == udf_roles.pm
        assert log.message.startswith("Created udf.userdefinedform")

    def test_update_logs_and_keeps_creator(self, udf_roles, udf_data, data):
        form = forms.UDFForm(
            data | {"name": "Renamed"}, instance=udf_data.form, user=udf_roles.editor
        )
        assert form.is_valid(), form.errors
        with reversion.create_revision():
            instance = form.save()
        assert instance.creator == udf_roles.creator
        assert instance.name == "Renamed"
        assert Log.objects.get(
            content_type=ContentType.objects.get_for_model(instance),
            object_id=instance.id,
        ).message.startswith("Updated")

    def test_save_without_commit(self, udf_roles, data):
        form = forms.UDFForm(data, user=udf_roles.pm)
        assert form.is_valid()
        n = Log.objects.count()
        instance = form.save(commit=False)
        assert instance.id is None
        assert Log.objects.count() == n

    def test_name_unique_for_creator(self, udf_roles, udf_data, data):
        form = forms.UDFForm(data | {"name": "demo form"}, user=udf_roles.creator)
        assert not form.is_valid()
        assert form.errors["name"] == ["The UDF name must be unique for your account."]

    def test_name_may_be_reused_by_others(self, udf_roles, udf_data, data):
        form = forms.UDFForm(data | {"name": "demo form"}, user=udf_roles.pm)
        assert form.is_valid(), form.errors

    def test_update_same_name_allowed(self, udf_roles, udf_data, data):
        form = forms.UDFForm(
            data | {"name": "demo form"}, instance=udf_data.form, user=udf_roles.creator
        )
        assert form.is_valid(), form.errors

    @pytest.mark.parametrize(
        "schema",
        [
            "not json",
            json.dumps({}),
            json.dumps({"fields": [{"name": "a", "type": "nothing"}]}),
            json.dumps({"fields": [{"name": "a", "type": "char"}, {"name": "a", "type": "char"}]}),
        ],
    )
    def test_invalid_schema(self, udf_roles, data, schema):
        form = forms.UDFForm(data | {"schema": schema}, user=udf_roles.pm)
        assert not form.is_valid()
        assert "schema" in form.errors

    def test_assessments_limited_to_creator_visible(self, udf_roles, udf_data):
        hidden = baker.make("assessment.Assessment")  # pm has no role
        form = forms.UDFForm(user=udf_roles.pm)
        choices = form.fields["assessments"].queryset
        assert udf_data.assessment in choices
        assert hidden not in choices
        assert str(udf_roles.pm) in form.fields["assessments"].help_text

    def test_assessments_for_existing_use_creator(self, udf_roles, udf_data):
        # a staff editing a creator's form only sees what the creator can view
        form = forms.UDFForm(instance=udf_data.form, user=udf_roles.admin)
        assert str(udf_data.creator) in form.fields["assessments"].help_text

    def test_helper(self, udf_roles, udf_data):
        create = forms.UDFForm(user=udf_roles.pm).helper
        assert create.layout[0].legend == "Create a set of User Defined Fields (UDF)"
        assert "deprecated" not in [p.name for p in create.layout.get_field_names()]
        update = forms.UDFForm(instance=udf_data.form, user=udf_roles.creator).helper
        assert update.layout[0].legend == "Update User Defined Fields (UDF)"
        assert "deprecated" in [p.name for p in update.layout.get_field_names()]

    def test_schema_field_help(self, udf_roles):
        form = forms.UDFForm(user=udf_roles.pm)
        assert "load-example" in form.fields["schema"].help_text
        assert form.fields["schema"].label_append_button["btn_attrs"]["hx-post"]


class TestSchemaPreviewForm:
    def test_valid(self):
        form = forms.SchemaPreviewForm({"schema": json.dumps(SCHEMA)})
        assert form.is_valid()

    @pytest.mark.parametrize("schema", ["", "not json", "{}"])
    def test_invalid(self, schema):
        form = forms.SchemaPreviewForm({"schema": schema})
        assert not form.is_valid()


@pytest.mark.django_db
class TestModelBindingForm:
    def _data(self, udf_data, model="endpoint", prefix="model-new"):
        ct = ContentType.objects.get_by_natural_key("animal", model)
        return {f"{prefix}-form": udf_data.form.id, f"{prefix}-content_type": ct.id}

    def test_create(self, udf_roles, udf_data):
        form = forms.ModelBindingForm(
            self._data(udf_data), parent=udf_data.assessment, user=udf_roles.creator
        )
        assert form.is_valid(), form.errors
        binding = form.save()
        assert binding.assessment == udf_data.assessment
        assert binding.creator == udf_roles.creator
        assert binding.content_type.model == "endpoint"

    @pytest.mark.parametrize("model", ["animalgroup", "endpoint"])
    def test_supported_models(self, udf_roles, udf_data, model):
        form = forms.ModelBindingForm(
            self._data(udf_data, model), parent=udf_data.assessment, user=udf_roles.creator
        )
        assert form.is_valid(), form.errors

    def test_unsupported_model(self, udf_roles, udf_data):
        form = forms.ModelBindingForm(
            self._data(udf_data, "experiment"), parent=udf_data.assessment, user=udf_roles.creator
        )
        assert not form.is_valid()
        assert "content_type" in form.errors

    def test_duplicate_content_type(self, udf_roles, udf_data):
        data = self._data(udf_data, "endpoint")
        baker.make(
            "udf.ModelBinding",
            assessment=udf_data.assessment,
            content_type=ContentType.objects.get_for_model(Endpoint),
            form=udf_data.form,
            creator=udf_data.creator,
        )
        form = forms.ModelBindingForm(data, parent=udf_data.assessment, user=udf_roles.creator)
        assert not form.is_valid()

    def test_form_choices_limited_to_available(self, udf_roles, udf_data):
        hidden = baker.make("udf.UserDefinedForm", schema={"fields": []})
        form = forms.ModelBindingForm(parent=udf_data.assessment, user=udf_roles.creator)
        assert set(form.fields["form"].queryset) == {udf_data.form}
        assert hidden not in form.fields["form"].queryset

    def test_form_choices_include_assessment_forms(self, udf_roles, udf_data):
        shared = baker.make("udf.UserDefinedForm", schema={"fields": []})
        shared.assessments.add(udf_data.assessment)
        form = forms.ModelBindingForm(parent=udf_data.assessment, user=udf_roles.pm)
        assert set(form.fields["form"].queryset) == {shared}

    def test_update_prefix(self, udf_roles, udf_data):
        binding = udf_data.model_binding
        data = self._data(udf_data, "endpoint", prefix=f"model-{binding.id}")
        form = forms.ModelBindingForm(data, instance=binding, user=udf_roles.creator)
        assert form.prefix == f"model-{binding.id}"
        assert form.is_valid(), form.errors
        assert form.save().content_type.model == "endpoint"

    def test_update_includes_assessment_forms(self, udf_roles, udf_data):
        # forms shared with the assessment remain available when updating a binding
        udf_data.form.assessments.add(udf_data.assessment)
        form = forms.ModelBindingForm(instance=udf_data.model_binding, user=udf_roles.team)
        assert udf_data.form in form.fields["form"].queryset

    def test_helper(self, udf_roles, udf_data):
        form = forms.ModelBindingForm(parent=udf_data.assessment, user=udf_roles.creator)
        assert form.helper.form_tag is False


@pytest.mark.django_db
class TestTagBindingForm:
    @pytest.fixture
    def new_tag(self, udf_data):
        return ReferenceFilterTag.create_tag(udf_data.assessment.id, name="Animal Study")

    def test_create(self, udf_roles, udf_data, new_tag):
        data = {"tag-new-form": udf_data.form.id, "tag-new-tag": new_tag.id}
        form = forms.TagBindingForm(data, parent=udf_data.assessment, user=udf_roles.creator)
        assert form.is_valid(), form.errors
        binding = form.save()
        assert binding.assessment == udf_data.assessment
        assert binding.creator == udf_roles.creator
        assert binding.tag == new_tag

    def test_tag_choices_nested_names(self, udf_roles, udf_data, new_tag):
        child = ReferenceFilterTag.create_tag(
            udf_data.assessment.id, parent_id=new_tag.id, name="Child"
        )
        form = forms.TagBindingForm(parent=udf_data.assessment, user=udf_roles.creator)
        choices = dict(form.fields["tag"].choices)
        assert choices[new_tag.id] == "━ Animal Study"
        assert choices[child.id] == "━ ━ Child"
        assert udf_data.tag.id in choices

    def test_tag_from_other_assessment(self, udf_roles, udf_data):
        other = baker.make("assessment.Assessment")
        other_tag = ReferenceFilterTag.create_tag(other.id, name="Other")
        data = {"tag-new-form": udf_data.form.id, "tag-new-tag": other_tag.id}
        form = forms.TagBindingForm(data, parent=udf_data.assessment, user=udf_roles.creator)
        assert not form.is_valid()
        assert "tag" in form.errors

    def test_duplicate_tag(self, udf_roles, udf_data):
        data = {"tag-new-form": udf_data.form.id, "tag-new-tag": udf_data.tag.id}
        form = forms.TagBindingForm(data, parent=udf_data.assessment, user=udf_roles.creator)
        assert not form.is_valid()

    def test_update_prefix(self, udf_roles, udf_data, new_tag):
        binding = udf_data.tag_binding
        data = {f"tag-{binding.id}-form": udf_data.form.id, f"tag-{binding.id}-tag": new_tag.id}
        form = forms.TagBindingForm(data, instance=binding, user=udf_roles.creator)
        assert form.prefix == f"tag-{binding.id}"
        assert form.is_valid(), form.errors
        assert form.save().tag == new_tag

    def test_form_choices_limited_to_available(self, udf_roles, udf_data):
        hidden = baker.make("udf.UserDefinedForm", schema={"fields": []})
        form = forms.TagBindingForm(parent=udf_data.assessment, user=udf_roles.creator)
        assert hidden not in form.fields["form"].queryset

    def test_update_includes_assessment_forms(self, udf_roles, udf_data):
        udf_data.form.assessments.add(udf_data.assessment)
        form = forms.TagBindingForm(instance=udf_data.tag_binding, user=udf_roles.team)
        assert udf_data.form in form.fields["form"].queryset

    def test_helper(self, udf_roles, udf_data):
        form = forms.TagBindingForm(parent=udf_data.assessment, user=udf_roles.creator)
        assert form.helper.form_tag is False


@pytest.mark.django_db
class TestUDFModelFormMixin:
    """Tested using the study form, which includes the mixin."""

    def _form(self, udf_data, **kw):
        from hawc.apps.study.forms import StudyForm

        return StudyForm(instance=udf_data.study, **kw)

    def test_field_added_with_binding(self, udf_data):
        form = self._form(udf_data)
        assert form.model_binding == udf_data.model_binding
        assert isinstance(form.fields["udf"], DynamicFormField)
        assert form.fields["udf"].label == "User Defined Fields"
        assert form.fields["udf"].initial == {"field1": "test", "field2": 123}

    def test_field_initial_without_content(self, udf_data):
        other = baker.make("study.Study", assessment=udf_data.assessment)
        from hawc.apps.study.forms import StudyForm

        form = StudyForm(instance=other)
        assert form.fields["udf"].initial is None

    def test_no_field_without_binding(self, udf_data):
        udf_data.model_binding.delete()
        form = self._form(udf_data)
        assert form.model_binding is None
        assert "udf" not in form.fields

    def test_empty_schema_hidden_field(self, udf_data):
        udf_data.form.schema = {"fields": []}
        udf_data.form.save()
        models.ModelBinding.objects.get(id=udf_data.model_binding.id).save()  # clear cache
        form = self._form(udf_data)
        assert form.fields["udf"].widget.is_hidden
