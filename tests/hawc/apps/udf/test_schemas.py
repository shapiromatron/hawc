import pytest
from model_bakery import baker
from pydantic import ValidationError

from hawc.apps.udf import schemas

from .data import build_udf_data


@pytest.fixture
def tag_content(udf_data):
    return {
        "assessment": udf_data.assessment.id,
        "tag_binding": udf_data.tag_binding.id,
        "reference": udf_data.reference.id,
        "content": {"field1": "updated data", "field2": 1234},
    }


@pytest.fixture
def model_content(udf_data):
    return {
        "assessment": udf_data.assessment.id,
        "content_type": "study.study",
        "object_id": udf_data.study.id,
        "content": {"field1": "updated data", "field2": 1234},
    }


@pytest.mark.django_db
class TestModifyTagUDFContent:
    def test_success(self, udf_data, tag_content):
        obj = schemas.ModifyTagUDFContent.model_validate(tag_content)
        assert obj.tag_binding_obj == udf_data.tag_binding
        assert obj.reference_obj == udf_data.reference

    def test_binding_not_found(self, tag_content):
        tag_content["tag_binding"] = 999999
        with pytest.raises(ValidationError, match="Tag binding not found"):
            schemas.ModifyTagUDFContent.model_validate(tag_content)

    def test_binding_other_assessment(self, tag_content):
        other = build_udf_data()
        tag_content["tag_binding"] = other.tag_binding.id
        with pytest.raises(ValidationError, match="Tag binding not found"):
            schemas.ModifyTagUDFContent.model_validate(tag_content)

    def test_reference_not_found(self, tag_content):
        tag_content["reference"] = 999999
        with pytest.raises(ValidationError, match="Reference not found"):
            schemas.ModifyTagUDFContent.model_validate(tag_content)

    def test_reference_other_assessment(self, tag_content):
        tag_content["reference"] = baker.make("lit.Reference").id
        with pytest.raises(ValidationError, match="Reference not found"):
            schemas.ModifyTagUDFContent.model_validate(tag_content)

    @pytest.mark.parametrize("content", [{}, {"field1": "text", "field2": "not a number"}])
    def test_invalid_content(self, tag_content, content):
        tag_content["content"] = content
        with pytest.raises(ValidationError, match="field"):
            schemas.ModifyTagUDFContent.model_validate(tag_content)

    @pytest.mark.parametrize("field", ["reference", "tag_binding"])
    def test_ids_must_be_positive(self, tag_content, field):
        tag_content[field] = 0
        with pytest.raises(ValidationError):
            schemas.ModifyTagUDFContent.model_validate(tag_content)


@pytest.mark.django_db
class TestModifyModelUDFContent:
    def test_success(self, udf_data, model_content):
        obj = schemas.ModifyModelUDFContent.model_validate(model_content)
        assert obj.obj.id == udf_data.study.id
        assert obj.binding_obj == udf_data.model_binding
        assert obj.content_type_obj.model == "study"

    @pytest.mark.parametrize("value", ["study", "study.study.extra", ""])
    def test_content_type_format(self, model_content, value):
        model_content["content_type"] = value
        with pytest.raises(ValidationError, match="app_label"):
            schemas.ModifyModelUDFContent.model_validate(model_content)

    def test_content_type_not_found(self, model_content):
        model_content["content_type"] = "study.nothing"
        with pytest.raises(ValidationError, match="Content type not found"):
            schemas.ModifyModelUDFContent.model_validate(model_content)

    def test_object_not_found(self, model_content):
        model_content["object_id"] = 999999
        with pytest.raises(ValidationError, match="Object not found"):
            schemas.ModifyModelUDFContent.model_validate(model_content)

    def test_object_other_assessment(self, model_content):
        other = build_udf_data()
        model_content["object_id"] = other.study.id
        with pytest.raises(ValidationError, match="Object not found"):
            schemas.ModifyModelUDFContent.model_validate(model_content)

    def test_binding_not_found(self, udf_data, model_content):
        udf_data.model_binding.delete()
        with pytest.raises(ValidationError, match="Model binding not found"):
            schemas.ModifyModelUDFContent.model_validate(model_content)

    def test_invalid_content(self, model_content):
        model_content["content"] = {}
        with pytest.raises(ValidationError, match="field1"):
            schemas.ModifyModelUDFContent.model_validate(model_content)
