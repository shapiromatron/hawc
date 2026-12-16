import pytest

from hawc.apps.invitro import models

from .data import build_invitro_data


@pytest.fixture
def other(iv_data):
    """An unpublished in vitro study in a different assessment, with a different chemical."""
    data = build_invitro_data(published=False, short_citation="Bar et al. 2021")
    data.chemical.name = "Aspirin"
    data.chemical.save()
    data.endpoint.effect = "apoptosis"
    data.endpoint.save()
    return data


def check_assessment_qs(model, attr, iv_data, other):
    """Check that `get_qs` only returns objects in the requested assessment."""
    expected = getattr(iv_data, attr)
    expected = expected if isinstance(expected, list) else [expected]
    ids = {obj.id for obj in model.objects.get_qs(iv_data.assessment.id)}
    assert ids == {obj.id for obj in expected}
    assert model.objects.get_qs().count() > len(expected)


@pytest.mark.django_db
class TestIVChemicalManager:
    def test_get_qs(self, iv_data, other):
        check_assessment_qs(models.IVChemical, "chemical", iv_data, other)

    def test_get_choices(self, iv_data, other):
        assert list(models.IVChemical.objects.get_choices(iv_data.assessment.id)) == [
            ("Bisphenol A", "Bisphenol A")
        ]
        assert list(models.IVChemical.objects.get_choices(other.assessment.id)) == [
            ("Aspirin", "Aspirin")
        ]


@pytest.mark.django_db
class TestIVEndpointManager:
    def test_get_qs(self, iv_data, other):
        check_assessment_qs(models.IVEndpoint, "endpoint", iv_data, other)

    def test_get_effect_choices(self, iv_data, other):
        manager = models.IVEndpoint.objects
        assert list(manager.get_effect_choices(iv_data.assessment.id)) == [
            ("viability", "viability")
        ]
        assert list(manager.get_effect_choices(other.assessment.id)) == [("apoptosis", "apoptosis")]

    def test_published(self, iv_data, other):
        manager = models.IVEndpoint.objects
        assert list(manager.published(iv_data.assessment.id)) == [iv_data.endpoint]
        assert list(manager.published(other.assessment.id)) == []
        # without an assessment, all published endpoints are returned
        assert list(manager.published()) == [iv_data.endpoint]


@pytest.mark.django_db
class TestIVCellTypeManager:
    def test_get_qs(self, iv_data, other):
        check_assessment_qs(models.IVCellType, "cell_type", iv_data, other)


@pytest.mark.django_db
class TestIVExperimentManager:
    def test_get_qs(self, iv_data, other):
        check_assessment_qs(models.IVExperiment, "experiment", iv_data, other)


@pytest.mark.django_db
class TestIVEndpointGroupManager:
    def test_get_qs(self, iv_data, other):
        check_assessment_qs(models.IVEndpointGroup, "groups", iv_data, other)


@pytest.mark.django_db
class TestIVBenchmarkManager:
    def test_get_qs(self, iv_data, other):
        check_assessment_qs(models.IVBenchmark, "benchmark", iv_data, other)
