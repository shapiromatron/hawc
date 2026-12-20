import pytest
from model_bakery import baker

from hawc.apps.lit.models import ReferenceFilterTag
from hawc.apps.udf import models

from .data import build_udf_data


@pytest.fixture
def other(udf_data):
    """UDF data in a different assessment."""
    return build_udf_data()


@pytest.mark.django_db
class TestAssessmentManagers:
    @pytest.mark.parametrize(
        ("model", "attr"),
        [
            (models.ModelBinding, "model_binding"),
            (models.TagBinding, "tag_binding"),
            (models.ModelUDFContent, "model_content"),
            (models.TagUDFContent, "tag_content"),
        ],
    )
    def test_assessment_qs(self, udf_data, other, model, attr):
        qs = model.objects.assessment_qs(udf_data.assessment.id)
        assert list(qs) == [getattr(udf_data, attr)]


@pytest.mark.django_db
class TestModelUDFContentQuerySet:
    def test_filter_content_type(self, udf_data):
        qs = models.ModelUDFContent.objects.all()
        assert list(qs.filter_content_type("study", "study")) == [udf_data.model_content]
        assert qs.filter_content_type("animal", "endpoint").count() == 0


@pytest.mark.django_db
class TestTagUDFContentQuerySet:
    def test_filter_tag(self, udf_data):
        qs = models.TagUDFContent.objects.all()
        assert list(qs.filter_tag(udf_data.tag.id)) == [udf_data.tag_content]
        assert qs.filter_tag(0).count() == 0

    def test_consensus_tags_only_no_bindings(self, db):
        assessment = baker.make("assessment.Assessment")
        qs = models.TagUDFContent.objects.all().consensus_tags_only(assessment.id)
        assert qs.count() == 0

    def test_consensus_tags_only_one_binding(self, udf_data, other):
        qs = models.TagUDFContent.objects.all().consensus_tags_only(udf_data.assessment.id)
        assert list(qs) == [udf_data.tag_content]

    def test_consensus_tags_only_requires_tag(self, udf_data):
        # content on a reference which no longer has the bound tag is not part of the consensus
        udf_data.reference.tags.clear()
        qs = models.TagUDFContent.objects.all().consensus_tags_only(udf_data.assessment.id)
        assert qs.count() == 0

    def test_consensus_tags_only_descendant_tags(self, udf_data):
        child = ReferenceFilterTag.create_tag(
            udf_data.assessment.id, parent_id=udf_data.tag.id, name="Child"
        )
        udf_data.reference.tags.clear()
        udf_data.reference.tags.add(child)
        qs = models.TagUDFContent.objects.all().consensus_tags_only(udf_data.assessment.id)
        assert list(qs) == [udf_data.tag_content]

    def test_consensus_tags_only_multiple_bindings(self, udf_data):
        tag2 = ReferenceFilterTag.create_tag(udf_data.assessment.id, name="Animal Study")
        binding2 = baker.make(
            "udf.TagBinding",
            assessment=udf_data.assessment,
            tag=tag2,
            form=udf_data.form,
            creator=udf_data.creator,
        )
        reference2 = baker.make("lit.Reference", assessment=udf_data.assessment)
        reference2.tags.add(tag2)
        content2 = baker.make(
            "udf.TagUDFContent", reference=reference2, tag_binding=binding2, content={}
        )
        qs = models.TagUDFContent.objects.all().consensus_tags_only(udf_data.assessment.id)
        assert set(qs) == {udf_data.tag_content, content2}


@pytest.mark.django_db
class TestUserDefinedFormQuerySet:
    @pytest.fixture
    def forms(self, udf_data):
        """The form from `udf_data` (private, created by creator) plus other forms."""
        user = baker.make("myuser.HAWCUser")
        make = lambda **kw: baker.make("udf.UserDefinedForm", schema={"fields": []}, **kw)  # noqa: E731
        return {
            "private": udf_data.form,
            "published": make(creator=user, published=True),
            "unrelated": make(creator=user),
            "deprecated": make(creator=user, published=True, deprecated=True),
            "user": user,
        }

    def test_staff_sees_all_not_deprecated(self, forms):
        staff = baker.make("myuser.HAWCUser", is_staff=True)
        qs = models.UserDefinedForm.objects.all().get_available_udfs(staff)
        assert set(qs) == {forms["private"], forms["published"], forms["unrelated"]}

    def test_creator(self, udf_data, forms):
        qs = models.UserDefinedForm.objects.all().get_available_udfs(udf_data.creator)
        assert set(qs) == {forms["private"], forms["published"]}

    def test_editor(self, udf_data, forms):
        qs = models.UserDefinedForm.objects.all().get_available_udfs(udf_data.editor)
        assert set(qs) == {forms["private"], forms["published"]}

    def test_published_only(self, forms):
        other = baker.make("myuser.HAWCUser")
        qs = models.UserDefinedForm.objects.all().get_available_udfs(other)
        assert list(qs) == [forms["published"]]

    def test_assessment(self, udf_data, forms):
        other = baker.make("myuser.HAWCUser")
        forms["unrelated"].assessments.add(udf_data.assessment)
        qs = models.UserDefinedForm.objects.all().get_available_udfs(other, udf_data.assessment)
        assert set(qs) == {forms["published"], forms["unrelated"]}

    def test_distinct(self, udf_data, forms):
        # matches on multiple conditions, but is only returned once
        forms["published"].editors.add(udf_data.creator)
        forms["published"].assessments.add(udf_data.assessment)
        qs = models.UserDefinedForm.objects.all().get_available_udfs(
            udf_data.creator, udf_data.assessment
        )
        assert list(qs).count(forms["published"]) == 1
