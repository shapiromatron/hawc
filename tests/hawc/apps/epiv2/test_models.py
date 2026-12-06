import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.epiv2 import constants, models


@pytest.mark.django_db
class TestDesign:
    def test_str(self, epiv2_data):
        assert str(epiv2_data.design) == "Population 1"

    def test_get_assessment_and_study(self, epiv2_data):
        assert epiv2_data.design.get_assessment() == epiv2_data.assessment
        assert epiv2_data.design.get_study() == epiv2_data.study

    def test_urls(self, epiv2_data):
        pk = epiv2_data.design.pk
        assert epiv2_data.design.get_absolute_url() == reverse("epiv2:design_detail", args=(pk,))
        assert epiv2_data.design.get_update_url() == reverse("epiv2:design_update", args=(pk,))
        assert epiv2_data.design.get_delete_url() == reverse("epiv2:design_delete", args=(pk,))

    def test_age_profile_display(self, epiv2_data):
        assert epiv2_data.design.get_age_profile_display() == (
            "Adults, Children and adolescents <18 yrs"
        )
        epiv2_data.design.age_profile = []
        assert epiv2_data.design.get_age_profile_display() == ""

    def test_verbose_name(self):
        assert models.Design._meta.verbose_name == "Study Population"

    def test_defaults(self, epiv2_data):
        design = baker.make(
            "epiv2.Design",
            study=epiv2_data.study,
            study_design=constants.StudyDesign.CO,
            source=constants.Source.GP,
            age_profile=[],
            participant_n=1,
        )
        assert design.sex == constants.Sex.BOTH

    def test_cascade_delete(self, epiv2_data):
        epiv2_data.design.delete()
        for model in (
            models.Chemical,
            models.Exposure,
            models.ExposureLevel,
            models.Outcome,
            models.AdjustmentFactor,
            models.DataExtraction,
        ):
            assert model.objects.count() == 0


@pytest.mark.django_db
class TestChemical:
    def test_str(self, epiv2_data):
        assert str(epiv2_data.chemical) == "BPA"

    def test_get_assessment_and_study(self, epiv2_data):
        assert epiv2_data.chemical.get_assessment() == epiv2_data.assessment
        assert epiv2_data.chemical.get_study() == epiv2_data.study

    def test_clone(self, epiv2_data):
        clone = models.Chemical.objects.get(pk=epiv2_data.chemical.pk).clone()
        assert clone.pk != epiv2_data.chemical.pk
        assert clone.name == "BPA (2)"
        assert models.Chemical.objects.count() == 2
        assert models.Chemical.objects.get(pk=epiv2_data.chemical.pk).name == "BPA"

    def test_clone_twice_increments(self, epiv2_data):
        clone = epiv2_data.chemical.clone()
        clone = models.Chemical.objects.get(pk=clone.pk).clone()
        assert clone.name == "BPA (3)"


@pytest.mark.django_db
class TestExposure:
    def test_str(self, epiv2_data):
        assert str(epiv2_data.exposure) == "Exposure 1"

    def test_get_assessment_and_study(self, epiv2_data):
        assert epiv2_data.exposure.get_assessment() == epiv2_data.assessment
        assert epiv2_data.exposure.get_study() == epiv2_data.study

    def test_clone(self, epiv2_data):
        clone = models.Exposure.objects.get(pk=epiv2_data.exposure.pk).clone()
        assert clone.pk != epiv2_data.exposure.pk
        assert clone.name == "Exposure 1 (2)"
        assert models.Exposure.objects.count() == 2
        assert models.Exposure.objects.get(pk=epiv2_data.exposure.pk).name == "Exposure 1"


@pytest.mark.django_db
class TestExposureLevel:
    def test_str(self, epiv2_data):
        assert str(epiv2_data.exposure_level) == "Level 1"

    def test_get_assessment_and_study(self, epiv2_data):
        assert epiv2_data.exposure_level.get_assessment() == epiv2_data.assessment
        assert epiv2_data.exposure_level.get_study() == epiv2_data.study

    @pytest.mark.parametrize(
        ("median", "mean", "units", "expected"),
        [
            (1.5, 2.5, "ng/mL", "1.5 ng/mL"),  # median is preferred
            (None, 2.5, "ng/mL", "2.5 ng/mL"),
            (0.0, None, "", "0.0"),  # zero is a value
            (1.5, None, "", "1.5"),
            (None, None, "ng/mL", "-"),  # units without a value
            (None, None, "", "-"),
        ],
    )
    def test_exposure_html(self, median, mean, units, expected):
        level = models.ExposureLevel(name="a", median=median, mean=mean, units=units)
        assert level.exposure_html() == expected

    def test_clone(self, epiv2_data):
        clone = models.ExposureLevel.objects.get(pk=epiv2_data.exposure_level.pk).clone()
        assert clone.pk != epiv2_data.exposure_level.pk
        assert clone.name == "Level 1 (2)"
        assert models.ExposureLevel.objects.count() == 2
        assert models.ExposureLevel.objects.get(pk=epiv2_data.exposure_level.pk).name == "Level 1"

    def test_defaults(self, epiv2_data):
        level = baker.make(
            "epiv2.ExposureLevel",
            design=epiv2_data.design,
            chemical=epiv2_data.chemical,
            exposure_measurement=epiv2_data.exposure,
        )
        assert level.variance_type == constants.VarianceType.NA
        assert level.ci_type == constants.ConfidenceIntervalType.NA


@pytest.mark.django_db
class TestOutcome:
    def test_str(self, epiv2_data):
        assert str(epiv2_data.outcome) == "Systolic"

    def test_get_assessment_and_study(self, epiv2_data):
        assert epiv2_data.outcome.get_assessment() == epiv2_data.assessment
        assert epiv2_data.outcome.get_study() == epiv2_data.study

    def test_clone(self, epiv2_data):
        clone = models.Outcome.objects.get(pk=epiv2_data.outcome.pk).clone()
        assert clone.pk != epiv2_data.outcome.pk
        assert clone.endpoint == "Systolic (2)"
        assert models.Outcome.objects.count() == 2
        assert models.Outcome.objects.get(pk=epiv2_data.outcome.pk).endpoint == "Systolic"


@pytest.mark.django_db
class TestAdjustmentFactor:
    def test_str(self, epiv2_data):
        assert str(epiv2_data.factors) == "Set A"

    def test_get_assessment_and_study(self, epiv2_data):
        assert epiv2_data.factors.get_assessment() == epiv2_data.assessment
        assert epiv2_data.factors.get_study() == epiv2_data.study

    def test_clone(self, epiv2_data):
        clone = models.AdjustmentFactor.objects.get(pk=epiv2_data.factors.pk).clone()
        assert clone.pk != epiv2_data.factors.pk
        assert clone.name == "Set A (2)"
        assert models.AdjustmentFactor.objects.count() == 2
        assert models.AdjustmentFactor.objects.get(pk=epiv2_data.factors.pk).name == "Set A"


@pytest.mark.django_db
class TestDataExtraction:
    def test_get_assessment_and_study(self, epiv2_data):
        assert epiv2_data.data_extraction.get_assessment() == epiv2_data.assessment
        assert epiv2_data.data_extraction.get_study() == epiv2_data.study

    def test_verbose_name(self):
        assert models.DataExtraction._meta.verbose_name == "Quantitative data extraction"

    @pytest.mark.parametrize(
        ("estimate", "lcl", "ucl", "expected"),
        [
            (1.2, 1.0, 1.5, "1.2 [1.0, 1.5]"),
            (1.2, None, 1.5, "1.2"),
            (1.2, 1.0, None, "1.2"),
            (1.2, None, None, "1.2"),
            (0.0, 0.0, 0.0, "0.0"),  # zero bounds are treated as missing
            (None, None, None, "-"),
        ],
    )
    def test_get_estimate_value(self, estimate, lcl, ucl, expected):
        extraction = models.DataExtraction(effect_estimate=estimate, ci_lcl=lcl, ci_ucl=ucl)
        assert extraction.get_estimate_value() == expected

    def test_clone(self, epiv2_data):
        original = epiv2_data.data_extraction
        clone = models.DataExtraction.objects.get(pk=original.pk).clone()
        assert clone.pk != original.pk
        assert clone.exposure_rank == original.exposure_rank + 1 == 2
        assert models.DataExtraction.objects.count() == 2

    def test_defaults(self, epiv2_data):
        extraction = baker.make(
            "epiv2.DataExtraction",
            design=epiv2_data.design,
            outcome=epiv2_data.outcome,
            exposure_level=epiv2_data.exposure_level,
            effect_estimate=1,
        )
        assert extraction.significant == constants.Significant.NR
        assert extraction.ci_type == constants.ConfidenceIntervalType.P95
        assert extraction.adverse_direction == constants.AdverseDirection.UNSPECIFIED
        assert extraction.exposure_rank == 0
