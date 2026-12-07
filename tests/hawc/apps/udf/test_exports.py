import pandas as pd
import pytest
from model_bakery import baker

from hawc.apps.udf import exports, models

from .data import build_udf_data


class TestExpandContent:
    def test_prefix(self):
        df = pd.DataFrame({"content": [{"a": 1, "b": "x"}, {"a": 2}]})
        out = exports.expand_content(df, "content")
        assert out.columns.tolist() == ["content-field-a", "content-field-b"]
        assert out["content-field-a"].tolist() == [1, 2]

    def test_custom_prefix(self):
        df = pd.DataFrame({"content": [{"a": 1}]})
        assert exports.expand_content(df, "content", prefix="udf-").columns.tolist() == ["udf-a"]

    def test_skips_missing_content(self):
        df = pd.DataFrame({"content": [{"a": 1}, None]})
        out = exports.expand_content(df, "content")
        assert out.index.tolist() == [0]

    def test_flatten_lists(self):
        df = pd.DataFrame({"content": [{"a": [1, 2], "b": "x"}, {"a": [3], "b": "y"}]})
        out = exports.expand_content(df, "content", flatten=True)
        assert out["content-field-a"].tolist() == ["1|2", "3"]
        assert out["content-field-b"].tolist() == ["x", "y"]

    def test_no_flatten_keeps_lists(self):
        df = pd.DataFrame({"content": [{"a": [1, 2]}]})
        out = exports.expand_content(df, "content")
        assert out["content-field-a"].tolist() == [[1, 2]]


@pytest.mark.django_db
class TestModelUDFContentExporter:
    def test_export(self, udf_data):
        other = build_udf_data()  # noqa: F841
        qs = models.ModelUDFContent.objects.assessment_qs(udf_data.assessment)
        df = exports.ModelUDFContentExporter().get_df(qs)
        assert len(df) == 1
        row = df.iloc[0]
        assert row["content_type-app"] == "study"
        assert row["content_type-model"] == "study"
        assert row["pk"] == udf_data.model_content.id
        assert row["object_id"] == udf_data.study.id
        assert row["content-field-field1"] == "test"
        assert row["content-field-field2"] == 123

    def test_empty(self, udf_data):
        qs = models.ModelUDFContent.objects.none()
        df = exports.ModelUDFContentExporter().get_df(qs)
        assert df.empty


@pytest.mark.django_db
class TestTagUDFContentExporter:
    def test_export(self, udf_data):
        qs = models.TagUDFContent.objects.assessment_qs(udf_data.assessment.id)
        df = exports.TagUDFContentExporter().get_df(qs)
        assert len(df) == 1
        row = df.iloc[0]
        assert row["reference"] == udf_data.reference.id
        assert row["tag"] == udf_data.tag.id
        assert row["content-field-field1"] == "testing"
        assert row["content-field-field2"] == 321

    def test_multiple_contents(self, udf_data):
        reference = baker.make("lit.Reference", assessment=udf_data.assessment)
        baker.make(
            "udf.TagUDFContent",
            reference=reference,
            tag_binding=udf_data.tag_binding,
            content={"field1": "another", "field2": 1},
        )
        qs = models.TagUDFContent.objects.assessment_qs(udf_data.assessment.id)
        df = exports.TagUDFContentExporter().get_df(qs)
        assert sorted(df["content-field-field1"]) == ["another", "testing"]

    def test_empty(self, udf_data):
        df = exports.TagUDFContentExporter().get_df(models.TagUDFContent.objects.none())
        assert df.empty


@pytest.mark.django_db
class TestBindingExporters:
    def test_model_bindings(self, udf_data):
        qs = models.ModelBinding.objects.assessment_qs(udf_data.assessment)
        df = exports.ModelBindingContentExporter().get_df(qs)
        assert len(df) == 1
        row = df.iloc[0]
        assert row["content_type-app"] == "study"
        assert row["content_type-model"] == "study"
        assert row["model_binding-assessment"] == udf_data.assessment.id
        assert row["model_binding-form_id"] == udf_data.form.id
        assert row["model_binding-form_schema"] == udf_data.form.schema
        assert row["model_binding-creator"] == udf_data.creator.id

    def test_tag_bindings(self, udf_data):
        qs = models.TagBinding.objects.assessment_qs(udf_data.assessment)
        df = exports.TagBindingContentExporter().get_df(qs)
        assert len(df) == 1
        row = df.iloc[0]
        assert row["tag_binding-tag"] == udf_data.tag.id
        assert row["tag_binding-form_id"] == udf_data.form.id
        assert row["tag_binding-form_schema"] == udf_data.form.schema
