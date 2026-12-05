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


@pytest.mark.django_db
class TestAssessmentRelations:
    @pytest.mark.parametrize(
        ("model", "attr"),
        [
            (models.IVChemical, "chemical"),
            (models.IVCellType, "cell_type"),
            (models.IVExperiment, "experiment"),
            (models.IVEndpoint, "endpoint"),
            (models.IVEndpointGroup, "groups"),
            (models.IVBenchmark, "benchmark"),
        ],
    )
    def test_assessment_qs(self, iv_data, other, model, attr):
        # each manager only returns objects in the requested assessment
        ids = {obj.id for obj in model.objects.get_qs(iv_data.assessment.id)}
        expected = getattr(iv_data, attr)
        expected = expected if isinstance(expected, list) else [expected]
        assert ids == {obj.id for obj in expected}
        assert model.objects.get_qs().count() == 2 * len(expected)


@pytest.mark.django_db
class TestIVChemicalManager:
    def test_get_choices(self, iv_data, other):
        assert list(models.IVChemical.objects.get_choices(iv_data.assessment.id)) == [
            ("Bisphenol A", "Bisphenol A")
        ]
        assert list(models.IVChemical.objects.get_choices(other.assessment.id)) == [
            ("Aspirin", "Aspirin")
        ]


@pytest.mark.django_db
class TestIVEndpointManager:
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
