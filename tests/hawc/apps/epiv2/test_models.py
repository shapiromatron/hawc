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
class TestChildren:
    @pytest.mark.parametrize(
        ("attr", "text"),
        [
            ("chemical", "BPA"),
            ("exposure", "Exposure 1"),
            ("exposure_level", "Level 1"),
            ("outcome", "Systolic"),
            ("factors", "Set A"),
        ],
    )
    def test_str(self, epiv2_data, attr, text):
        assert str(getattr(epiv2_data, attr)) == text

    @pytest.mark.parametrize(
        "attr", ["chemical", "exposure", "exposure_level", "outcome", "factors", "data_extraction"]
    )
    def test_assessment_and_study(self, epiv2_data, attr):
        obj = getattr(epiv2_data, attr)
        assert obj.get_assessment() == epiv2_data.assessment
        assert obj.get_study() == epiv2_data.study

    @pytest.mark.parametrize(
        ("attr", "field", "expected"),
        [
            ("chemical", "name", "BPA (2)"),
            ("exposure", "name", "Exposure 1 (2)"),
            ("exposure_level", "name", "Level 1 (2)"),
            ("outcome", "endpoint", "Systolic (2)"),
            ("factors", "name", "Set A (2)"),
        ],
    )
    def test_clone(self, epiv2_data, attr, field, expected):
        original = getattr(epiv2_data, attr)
        model = type(original)
        clone = model.objects.get(pk=original.pk).clone()
        assert clone.pk != original.pk
        assert getattr(clone, field) == expected
        assert model.objects.count() == 2
        assert getattr(model.objects.get(pk=original.pk), field) != expected

    def test_clone_twice_increments(self, epiv2_data):
        clone = epiv2_data.chemical.clone()
        clone = models.Chemical.objects.get(pk=clone.pk).clone()
        assert clone.name == "BPA (3)"

    def test_clone_data_extraction(self, epiv2_data):
        original = epiv2_data.data_extraction
        clone = models.DataExtraction.objects.get(pk=original.pk).clone()
        assert clone.pk != original.pk
        assert clone.exposure_rank == original.exposure_rank + 1 == 2
        assert models.DataExtraction.objects.count() == 2

    def test_data_extraction_verbose_name(self):
        assert models.DataExtraction._meta.verbose_name == "Quantitative data extraction"


@pytest.mark.django_db
class TestExposureLevelHtml:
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


@pytest.mark.django_db
class TestDataExtractionEstimate:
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


@pytest.mark.django_db
class TestDefaults:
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
        outcome = baker.make("epiv2.Outcome", design=design, system="CV")
        level = baker.make(
            "epiv2.ExposureLevel",
            design=design,
            chemical=epiv2_data.chemical,
            exposure_measurement=epiv2_data.exposure,
        )
        assert level.variance_type == constants.VarianceType.NA
        assert level.ci_type == constants.ConfidenceIntervalType.NA
        extraction = baker.make(
            "epiv2.DataExtraction",
            design=design,
            outcome=outcome,
            exposure_level=level,
            effect_estimate=1,
        )
        assert extraction.significant == constants.Significant.NR
        assert extraction.ci_type == constants.ConfidenceIntervalType.P95
        assert extraction.adverse_direction == constants.AdverseDirection.UNSPECIFIED
        assert extraction.exposure_rank == 0
