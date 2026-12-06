from types import SimpleNamespace

from django.contrib.contenttypes.models import ContentType
from model_bakery import baker

from hawc.apps.lit.models import ReferenceFilterTag

SCHEMA = {
    "fields": [
        {"name": "field1", "type": "char"},
        {"name": "field2", "type": "integer"},
    ]
}


def build_udf_data(assessment=None) -> SimpleNamespace:
    """Build a small, complete user defined form object graph.

    Creates a form bound to both a tag and the study model, with saved content for a tagged
    reference and for a study. Not a fixture, so that other apps can reuse it.
    """
    assessment = assessment or baker.make("assessment.Assessment")
    creator = baker.make("myuser.HAWCUser")
    editor = baker.make("myuser.HAWCUser")
    form = baker.make(
        "udf.UserDefinedForm",
        name="demo form",
        description="a demo form",
        schema=SCHEMA,
        creator=creator,
        parent=None,
        deprecated=False,
        published=False,
    )
    form.editors.add(editor)
    tag = ReferenceFilterTag.create_tag(assessment.id, name="Human Study")
    tag_binding = baker.make(
        "udf.TagBinding", assessment=assessment, tag=tag, form=form, creator=creator
    )
    model_binding = baker.make(
        "udf.ModelBinding",
        assessment=assessment,
        content_type=ContentType.objects.get_by_natural_key("study", "study"),
        form=form,
        creator=creator,
    )
    reference = baker.make("lit.Reference", assessment=assessment)
    reference.tags.add(tag)
    tag_content = baker.make(
        "udf.TagUDFContent",
        reference=reference,
        tag_binding=tag_binding,
        content={"field1": "testing", "field2": 321},
    )
    study = baker.make("study.Study", assessment=assessment, published=True)
    model_content = baker.make(
        "udf.ModelUDFContent",
        model_binding=model_binding,
        content_type=model_binding.content_type,
        object_id=study.id,
        content={"field1": "test", "field2": 123},
    )
    return SimpleNamespace(
        assessment=assessment,
        creator=creator,
        editor=editor,
        form=form,
        tag=tag,
        tag_binding=tag_binding,
        model_binding=model_binding,
        reference=reference,
        tag_content=tag_content,
        study=study,
        model_content=model_content,
    )
