import pytest
from crispy_forms.utils import render_crispy_form
from django.urls import reverse
from model_bakery import baker

from hawc.apps.common.forms import BaseFormHelper
from hawc.apps.epiv2 import constants, forms

from .data import design_form_data, form_data


@pytest.mark.django_db
class TestDesignForm:
    def test_valid(self, epiv2_data):
        form = forms.DesignForm(design_form_data(epiv2_data), parent=epiv2_data.study)
        assert form.is_valid(), form.errors
        design = form.save()
        assert design.study == epiv2_data.study
        assert design.age_profile == ["AD"]
        assert [c.id for c in design.countries.all()] == [epiv2_data.country.id]

    def test_multiple_age_profiles(self, epiv2_data):
        data = design_form_data(epiv2_data, age_profile=["AD", "PW"])
        form = forms.DesignForm(data, parent=epiv2_data.study)
        assert form.is_valid(), form.errors
        assert form.save().age_profile == ["AD", "PW"]

    def test_required(self, epiv2_data):
        form = forms.DesignForm({}, parent=epiv2_data.study)
        assert not form.is_valid()
        assert {"summary", "study_design", "source", "age_profile", "participant_n"} <= set(
            form.errors
        )

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("study_design", "XX"),
            ("source", "XX"),
            ("age_profile", ["XX"]),
            ("sex", "X"),
            ("participant_n", -1),
        ],
    )
    def test_invalid_choices(self, epiv2_data, field, value):
        data = design_form_data(epiv2_data, **{field: value})
        form = forms.DesignForm(data, parent=epiv2_data.study)
        assert not form.is_valid()
        assert field in form.errors

    def test_rich_text_cleaned(self, epiv2_data):
        data = design_form_data(
            epiv2_data, criteria="<p>ok<script>alert(1)</script></p>", comments=""
        )
        form = forms.DesignForm(data, parent=epiv2_data.study)
        assert form.is_valid(), form.errors
        assert "<script>" not in form.cleaned_data["criteria"]

    def test_study_not_a_field(self, epiv2_data):
        assert "study" not in forms.DesignForm(parent=epiv2_data.study).fields

    def test_parent_sets_study(self, epiv2_data):
        form = forms.DesignForm(parent=epiv2_data.study)
        assert form.instance.study == epiv2_data.study

    def test_no_parent(self, epiv2_data):
        form = forms.DesignForm(instance=epiv2_data.design)
        assert form.instance.study == epiv2_data.study

    def test_update(self, epiv2_data):
        data = design_form_data(epiv2_data, summary="updated")
        form = forms.DesignForm(data, instance=epiv2_data.design)
        assert form.is_valid(), form.errors
        form.save()
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "updated"

    def test_helper_create(self, epiv2_data):
        form = forms.DesignForm(parent=epiv2_data.study)
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.form_tag is True
        assert helper.kwargs == {
            "legend_text": forms.DesignForm.CREATE_LEGEND,
            "help_text": forms.DesignForm.CREATE_HELP_TEXT,
            "cancel_url": epiv2_data.study.get_absolute_url(),
            "submit_text": "Next",
        }

    def test_helper_update(self, epiv2_data):
        helper = forms.DesignForm(instance=epiv2_data.design).helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.form_tag is False


@pytest.mark.django_db
class TestChildFormPrefix:
    @pytest.mark.parametrize(
        ("form_class", "prefix", "attr"),
        [
            (forms.ChemicalForm, "chemical", "chemical"),
            (forms.ExposureForm, "exposure", "exposure"),
            (forms.ExposureLevelForm, "exposurelevel", "exposure_level"),
            (forms.AdjustmentFactorForm, "adjustmentfactor", "factors"),
            (forms.OutcomeForm, "outcome", "outcome"),
            (forms.DataExtractionForm, "dataextraction", "data_extraction"),
        ],
    )
    def test_prefix(self, epiv2_data, form_class, prefix, attr):
        new = form_class(parent=epiv2_data.design)
        assert new.prefix == f"{prefix}-new"
        assert new.instance.design == epiv2_data.design
        assert "design" not in new.fields

        instance = getattr(epiv2_data, attr)
        existing = form_class(instance=instance)
        assert existing.prefix == f"{prefix}-{instance.pk}"
        assert existing.instance.design == epiv2_data.design
        assert isinstance(existing.helper, BaseFormHelper)
        assert existing.helper.form_tag is False


@pytest.mark.django_db
class TestChemicalForm:
    def test_valid(self, epiv2_data):
        form = forms.ChemicalForm(form_data(epiv2_data, "chemical"), parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        chemical = form.save()
        assert chemical.design == epiv2_data.design
        assert chemical.dsstox == epiv2_data.dsstox

    def test_dsstox_optional(self, epiv2_data):
        data = form_data(epiv2_data, "chemical", dsstox="")
        form = forms.ChemicalForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        assert form.save().dsstox is None

    def test_name_required(self, epiv2_data):
        form = forms.ChemicalForm({}, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "name" in form.errors

    def test_helper_create_button(self, epiv2_data):
        form = forms.ChemicalForm(parent=epiv2_data.design)
        html = render_crispy_form(form)
        assert reverse("assessment:dtxsid_create") in html
        assert "Add new DTXSID" in html


@pytest.mark.django_db
class TestExposureForm:
    def test_valid(self, epiv2_data):
        form = forms.ExposureForm(form_data(epiv2_data, "exposure"), parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        exposure = form.save()
        assert exposure.measurement_type == ["Air"]
        assert exposure.exposure_route == constants.ExposureRoute.UNKNOWN

    def test_custom_measurement_type(self, epiv2_data):
        data = form_data(
            epiv2_data,
            "exposure",
            measurement_type_0=["Air", "other"],
            measurement_type_1="custom a, custom b",
        )
        form = forms.ExposureForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        assert form.save().measurement_type == ["Air", "custom a", "custom b"]

    def test_widget_data_names(self, epiv2_data):
        form = forms.ExposureForm(parent=epiv2_data.design)
        assert form.fields["measurement_type"].widget.attrs["data-name"] == "measurement_type"
        assert form.fields["biomonitoring_matrix"].widget.attrs["data-name"] == (
            "biomonitoring_matrix"
        )

    def test_required(self, epiv2_data):
        form = forms.ExposureForm({}, parent=epiv2_data.design)
        assert not form.is_valid()
        assert {"name", "measurement_type"} <= set(form.errors)


@pytest.mark.django_db
class TestExposureLevelForm:
    def test_valid(self, epiv2_data):
        data = form_data(epiv2_data, "exposurelevel")
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        level = form.save()
        assert level.design == epiv2_data.design

    def test_querysets_restricted_to_design(self, epiv2_data):
        other = baker.make("epiv2.Design", study=epiv2_data.study, age_profile=[])
        other_chemical = baker.make("epiv2.Chemical", design=other)
        other_exposure = baker.make("epiv2.Exposure", design=other)
        form = forms.ExposureLevelForm(parent=epiv2_data.design)
        assert list(form.fields["chemical"].queryset) == [epiv2_data.chemical]
        assert list(form.fields["exposure_measurement"].queryset) == [epiv2_data.exposure]

        data = form_data(epiv2_data, "exposurelevel", chemical=other_chemical.id)
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "chemical" in form.errors

        data = form_data(epiv2_data, "exposurelevel", exposure_measurement=other_exposure.id)
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "exposure_measurement" in form.errors

    def test_variance_requires_type(self, epiv2_data):
        data = form_data(
            epiv2_data, "exposurelevel", variance=1, variance_type=constants.VarianceType.NA
        )
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "variance_type" in form.errors

        data = form_data(
            epiv2_data, "exposurelevel", variance=1, variance_type=constants.VarianceType.SD
        )
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors

    def test_variance_zero_requires_type(self, epiv2_data):
        data = form_data(
            epiv2_data, "exposurelevel", variance=0, variance_type=constants.VarianceType.NA
        )
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "variance_type" in form.errors

    @pytest.mark.parametrize("field", ["ci_ucl", "ci_lcl"])
    def test_interval_requires_type(self, epiv2_data, field):
        data = form_data(
            epiv2_data, "exposurelevel", ci_type=constants.ConfidenceIntervalType.NA, **{field: "1"}
        )
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "ci_type" in form.errors

        data = form_data(
            epiv2_data,
            "exposurelevel",
            ci_type=constants.ConfidenceIntervalType.P95,
            **{field: "1"},
        )
        form = forms.ExposureLevelForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors

    def test_update(self, epiv2_data):
        data = form_data(
            epiv2_data,
            "exposurelevel",
            prefix=epiv2_data.exposure_level.pk,
            name="updated",
            variance=0.2,
            variance_type=constants.VarianceType.SD,
        )
        form = forms.ExposureLevelForm(data, instance=epiv2_data.exposure_level)
        assert form.is_valid(), form.errors
        assert form.save().name == "updated"


@pytest.mark.django_db
class TestAdjustmentFactorAndOutcomeForms:
    def test_adjustment_factor(self, epiv2_data):
        form = forms.AdjustmentFactorForm(
            form_data(epiv2_data, "adjustmentfactor"), parent=epiv2_data.design
        )
        assert form.is_valid(), form.errors
        assert form.save().design == epiv2_data.design

    def test_adjustment_factor_required(self, epiv2_data):
        form = forms.AdjustmentFactorForm({}, parent=epiv2_data.design)
        assert not form.is_valid()
        assert {"name", "description"} <= set(form.errors)

    def test_outcome(self, epiv2_data):
        form = forms.OutcomeForm(form_data(epiv2_data, "outcome"), parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        assert form.save().system == constants.HealthOutcomeSystem.CV

    def test_outcome_required(self, epiv2_data):
        form = forms.OutcomeForm({}, parent=epiv2_data.design)
        assert not form.is_valid()
        assert {"system", "effect", "endpoint"} <= set(form.errors)


@pytest.mark.django_db
class TestDataExtractionForm:
    def test_valid(self, epiv2_data):
        data = form_data(epiv2_data, "dataextraction")
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        assert form.save().design == epiv2_data.design

    def test_empty_is_invalid(self, epiv2_data):
        form = forms.DataExtractionForm({}, parent=epiv2_data.design)
        assert not form.is_valid()
        assert {"outcome", "exposure_level", "effect_estimate"} <= set(form.errors)

    def test_querysets_restricted_to_design(self, epiv2_data):
        other = baker.make("epiv2.Design", study=epiv2_data.study, age_profile=[])
        other_outcome = baker.make("epiv2.Outcome", design=other)
        other_factors = baker.make("epiv2.AdjustmentFactor", design=other)
        form = forms.DataExtractionForm(parent=epiv2_data.design)
        assert list(form.fields["outcome"].queryset) == [epiv2_data.outcome]
        assert list(form.fields["exposure_level"].queryset) == [epiv2_data.exposure_level]
        assert list(form.fields["factors"].queryset) == [epiv2_data.factors]

        data = form_data(epiv2_data, "dataextraction", outcome=other_outcome.id)
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "outcome" in form.errors

        data = form_data(epiv2_data, "dataextraction", factors=other_factors.id)
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "factors" in form.errors

    def test_variance_requires_type(self, epiv2_data):
        data = form_data(
            epiv2_data, "dataextraction", variance=1, variance_type=constants.VarianceType.NA
        )
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "variance_type" in form.errors

        data = form_data(
            epiv2_data, "dataextraction", variance=1, variance_type=constants.VarianceType.SD
        )
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors

    @pytest.mark.parametrize("field", ["ci_ucl", "ci_lcl"])
    def test_bound_requires_type(self, epiv2_data, field):
        data = form_data(
            epiv2_data,
            "dataextraction",
            ci_type=constants.ConfidenceIntervalType.NA,
            **{field: 1},
        )
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert not form.is_valid()
        assert "ci_type" in form.errors

        data = form_data(
            epiv2_data,
            "dataextraction",
            ci_type=constants.ConfidenceIntervalType.P95,
            **{field: 1},
        )
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors

    def test_transforms_and_estimate_type(self, epiv2_data):
        data = form_data(
            epiv2_data,
            "dataextraction",
            exposure_transform_0="log10",
            outcome_transform_0="other",
            outcome_transform_1="custom",
            effect_estimate_type_0="Hazard Ratio (HR)",
        )
        form = forms.DataExtractionForm(data, parent=epiv2_data.design)
        assert form.is_valid(), form.errors
        extraction = form.save()
        assert extraction.exposure_transform == "log10"
        assert extraction.outcome_transform == "custom"
        assert extraction.effect_estimate_type == "Hazard Ratio (HR)"

    def test_update(self, epiv2_data):
        data = form_data(
            epiv2_data,
            "dataextraction",
            prefix=epiv2_data.data_extraction.pk,
            effect_estimate=2.5,
        )
        form = forms.DataExtractionForm(data, instance=epiv2_data.data_extraction)
        assert form.is_valid(), form.errors
        assert form.save().effect_estimate == 2.5
