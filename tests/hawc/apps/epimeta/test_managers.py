import pytest

from hawc.apps.epimeta import models

from .data import build_epimeta_data


@pytest.fixture
def other(meta_data):
    """Meta-analysis data in a different assessment."""
    return build_epimeta_data()


@pytest.mark.django_db
class TestManagers:
    def test_protocol_assessment_qs(self, meta_data, other):
        qs = models.MetaProtocol.objects.assessment_qs(meta_data.assessment.id)
        assert list(qs) == [meta_data.protocol]

    def test_result_assessment_qs(self, meta_data, other):
        qs = models.MetaResult.objects.assessment_qs(meta_data.assessment.id)
        assert list(qs) == [meta_data.result]

    def test_single_result_assessment_qs(self, meta_data, other):
        qs = models.SingleResult.objects.assessment_qs(meta_data.assessment.id)
        assert set(qs) == set(meta_data.singles)

    def test_result_published(self, meta_data, other):
        unpublished = build_epimeta_data(meta_data.assessment, published=False)
        qs = models.MetaResult.objects.published(meta_data.assessment.id)
        assert list(qs) == [meta_data.result]
        assert models.MetaResult.objects.assessment_qs(meta_data.assessment.id).count() == 2
        assert unpublished.result not in qs
