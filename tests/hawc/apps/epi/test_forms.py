import pytest
from crispy_forms.utils import render_crispy_form
from django.urls import reverse
from model_bakery import baker

from hawc.apps.common.forms import BaseFormHelper
from hawc.apps.epi import constants, forms, models


def formset_data(rows: list[dict], initial: int = 0, prefix: str = "form") -> dict:
    data = {
        f"{prefix}-TOTAL_FORMS": len(rows),
        f"{prefix}-INITIAL_FORMS": initial,
        f"{prefix}-MIN_NUM_FORMS": 0,
        f"{prefix}-MAX_NUM_FORMS": 1000,
    }
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"{prefix}-{i}-{key}"] = value
    return data


def study_population_data(d, **kw) -> dict:
    data = {
        "name": "New population",
        "design": constants.Design.CS,
        "age_profile": "Adults",
        "source": "Registry",
        "countries": [d.country.id],
        "region": "",
        "state": "",
        "eligible_n": "",
        "invited_n": "",
        "participant_n": 10,
        "comments": "",
        "inclusion_criteria": [d.inclusion.id],
        "exclusion_criteria": [d.exclusion.id],
        "confounding_criteria": [d.confounding.id],
    }
    data.update(kw)
    return data


def exposure_data(d, **kw) -> dict:
    data = {
        "name": "New exposure",
        "dtxsid": d.dsstox.pk,
        "oral": "on",
        "measured": "Blood",
        "metric": "Serum",
        "metric_units": d.units.id,
        "metric_description": "Concentration",
        "analytical_method": "LC-MS",
        "sampling_period": "",
        "age_of_exposure": "",
        "duration": "",
        "exposure_distribution": "",
        "n": 5,
        "description": "",
    }
    data.update(kw)
    return data


def outcome_data(d, **kw) -> dict:
    data = {
        "name": "New outcome",
        "effects": [d.effect_tag.id],
        "system": "Renal",
        "effect": "GFR",
        "effect_subtype": "",
        "diagnostic": constants.Diagnostic.MR,
        "diagnostic_description": "Chart review",
        "outcome_n": 10,
        "age_of_measurement": "",
        "summary": "",
    }
    data.update(kw)
    return data


def comparison_set_data(d, **kw) -> dict:
    data = {"name": "New comparison set", "exposure": d.exposure.id, "description": ""}
    data.update(kw)
    return data


def group_row(**kw) -> dict:
    row = {
        "name": "Group",
        "numeric": 1,
        "comparative_name": "",
        "sex": constants.Sex.B,
        "eligible_n": "",
        "invited_n": "",
        "participant_n": 10,
        "comments": "",
    }
    row.update(kw)
    return row


def result_data(d, **kw) -> dict:
    data = {
        "name": "New result",
        "comparison_set": d.comparison_set.id,
        "metric": d.metric.id,
        "metric_description": "",
        "metric_units": "",
        "data_location": "Table 2",
        "population_description": "",
        "dose_response": constants.DoseResponse.NA,
        "dose_response_details": "",
        "prevalence_incidence": "",
        "statistical_power": constants.StatisticalPower.NR,
        "statistical_power_details": "",
        "statistical_test_results": "",
        "trend_test": "",
        "estimate_type": constants.EstimateType.NONE,
        "variance_type": constants.VarianceType.NONE,
        "ci_units": 0.95,
        "comments": "",
        "resulttags": [d.effect_tag.id],
        "factors_applied": [d.adjustment_factor.id],
        "factors_considered": [],
    }
    data.update(kw)
    return data


def group_result_row(group, **kw) -> dict:
    row = {
        "group": group.id,
        "n": 10,
        "estimate": 1.5,
        "variance": "",
        "lower_ci": "",
        "upper_ci": "",
        "lower_range": "",
        "upper_range": "",
        "p_value_qualifier": constants.PValueQualifier.EQ,
        "p_value": 0.05,
        "main_finding_support": constants.MainFinding.I,
    }
    row.update(kw)
    return row


def assert_helper(helper, legend, cancel_url):
    assert isinstance(helper, BaseFormHelper)
    assert helper.kwargs["legend_text"] == legend
    assert helper.kwargs["cancel_url"] == cancel_url


@pytest.fixture
def other_assessment_data(epi_data):
    """Objects in a different assessment, which must not be selectable."""
    assessment = baker.make("assessment.Assessment")
    study = baker.make("study.Study", assessment=assessment, epi=True)
    sp = baker.make("epi.StudyPopulation", study=study)
    outcome = baker.make("epi.Outcome", assessment=assessment, study_population=sp)
    return {
        "assessment": assessment,
        "study_population": sp,
        "outcome": outcome,
        "criteria": baker.make("epi.Criteria", assessment=assessment, description="Other"),
        "factor": baker.make("epi.AdjustmentFactor", assessment=assessment, description="Other"),
        "exposure": baker.make("epi.Exposure", study_population=sp),
        "comparison_set": baker.make("epi.ComparisonSet", study_population=sp, outcome=None),
    }


@pytest.mark.django_db
class TestCriteriaForm:
    def test_valid(self, epi_data):
        form = forms.CriteriaForm({"description": "Newborn"}, parent=epi_data.assessment)
        assert form.is_valid(), form.errors
        criteria = form.save()
        assert criteria.assessment == epi_data.assessment
        assert criteria.description == "Newborn"

    def test_required(self, epi_data):
        form = forms.CriteriaForm({}, parent=epi_data.assessment)
        assert not form.is_valid()
        assert "description" in form.errors

    def test_unique_for_assessment(self, epi_data):
        form = forms.CriteriaForm(
            {"description": epi_data.inclusion.description}, parent=epi_data.assessment
        )
        assert not form.is_valid()
        assert "description" in form.errors

    def test_unique_only_within_assessment(self, epi_data, other_assessment_data):
        form = forms.CriteriaForm(
            {"description": epi_data.inclusion.description},
            parent=other_assessment_data["assessment"],
        )
        assert form.is_valid(), form.errors

    def test_widget_filters(self, epi_data):
        form = forms.CriteriaForm(parent=epi_data.assessment)
        assert form.fields["description"].widget.filters["assessment_id"] == epi_data.assessment.id

    def test_helper(self, epi_data):
        helper = forms.CriteriaForm(parent=epi_data.assessment).helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == forms.CriteriaForm.CREATE_LEGEND
        assert helper.kwargs["help_text"] == forms.CriteriaForm.CREATE_HELP_TEXT


@pytest.mark.django_db
class TestAdjustmentFactorForm:
    def test_valid(self, epi_data):
        form = forms.AdjustmentFactorForm({"description": "BMI"}, parent=epi_data.assessment)
        assert form.is_valid(), form.errors
        factor = form.save()
        assert factor.assessment == epi_data.assessment
        assert factor.description == "BMI"

    def test_required(self, epi_data):
        form = forms.AdjustmentFactorForm({}, parent=epi_data.assessment)
        assert not form.is_valid()
        assert "description" in form.errors

    def test_unique_for_assessment(self, epi_data):
        form = forms.AdjustmentFactorForm(
            {"description": epi_data.adjustment_factor.description}, parent=epi_data.assessment
        )
        assert not form.is_valid()
        assert "description" in form.errors

    def test_unique_only_within_assessment(self, epi_data, other_assessment_data):
        form = forms.AdjustmentFactorForm(
            {"description": epi_data.adjustment_factor.description},
            parent=other_assessment_data["assessment"],
        )
        assert form.is_valid(), form.errors

    def test_widget_filters(self, epi_data):
        form = forms.AdjustmentFactorForm(parent=epi_data.assessment)
        assert form.fields["description"].widget.filters["assessment_id"] == epi_data.assessment.id

    def test_helper(self, epi_data):
        helper = forms.AdjustmentFactorForm(parent=epi_data.assessment).helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == forms.AdjustmentFactorForm.CREATE_LEGEND
        assert helper.kwargs["help_text"] == forms.AdjustmentFactorForm.CREATE_HELP_TEXT


@pytest.mark.django_db
class TestStudyPopulationForm:
    def criteria(self, sp, criteria_type):
        return set(
            sp.spcriteria.filter(criteria_type=criteria_type).values_list("criteria_id", flat=True)
        )

    def test_create(self, epi_data):
        data = study_population_data(epi_data)
        form = forms.StudyPopulationForm(data, parent=epi_data.study)
        assert form.is_valid(), form.errors
        sp = form.save()
        assert sp.study == epi_data.study
        assert sp.pk != epi_data.study_population.pk
        assert list(sp.countries.all()) == [epi_data.country]
        assert self.criteria(sp, "I") == {epi_data.inclusion.id}
        assert self.criteria(sp, "E") == {epi_data.exclusion.id}
        assert self.criteria(sp, "C") == {epi_data.confounding.id}

    def test_save_no_commit_skips_criteria(self, epi_data):
        form = forms.StudyPopulationForm(study_population_data(epi_data), parent=epi_data.study)
        assert form.is_valid(), form.errors
        sp = form.save(commit=False)
        assert sp.pk is None
        assert models.StudyPopulationCriteria.objects.filter(study_population=sp.pk).count() == 0

    def test_update_replaces_criteria(self, epi_data):
        sp = epi_data.study_population
        data = study_population_data(
            epi_data,
            name="Renamed",
            inclusion_criteria=[epi_data.exclusion.id],
            exclusion_criteria=[],
            confounding_criteria=[epi_data.inclusion.id, epi_data.confounding.id],
        )
        form = forms.StudyPopulationForm(data, instance=sp)
        assert form.is_valid(), form.errors
        form.save()
        sp.refresh_from_db()
        assert sp.name == "Renamed"
        assert self.criteria(sp, "I") == {epi_data.exclusion.id}
        assert self.criteria(sp, "E") == set()
        assert self.criteria(sp, "C") == {epi_data.inclusion.id, epi_data.confounding.id}

    def test_update_initial(self, epi_data):
        form = forms.StudyPopulationForm(instance=epi_data.study_population)
        assert list(form.fields["inclusion_criteria"].initial) == [epi_data.inclusion]
        assert list(form.fields["exclusion_criteria"].initial) == [epi_data.exclusion]
        assert list(form.fields["confounding_criteria"].initial) == [epi_data.confounding]

    def test_help_text(self, epi_data):
        form = forms.StudyPopulationForm(parent=epi_data.study)
        for field in form.CRITERION_FIELDS:
            assert form.fields[field].help_text == models.StudyPopulation.CRITERIA_HELP_TEXTS[field]

    def test_comments_last(self, epi_data):
        form = forms.StudyPopulationForm(parent=epi_data.study)
        assert list(form.fields)[-1] == "comments"
        assert form.fields["comments"].label == "Recruitment description"

    def test_required(self, epi_data):
        form = forms.StudyPopulationForm({}, parent=epi_data.study)
        assert not form.is_valid()
        assert {"name", "design", "countries"} <= set(form.errors)
        assert "At least one country must be selected" in form.errors["countries"]

    def test_invalid_design(self, epi_data):
        data = study_population_data(epi_data, design="XX")
        form = forms.StudyPopulationForm(data, parent=epi_data.study)
        assert not form.is_valid()
        assert "design" in form.errors

    def test_criteria_limited_to_assessment(self, epi_data, other_assessment_data):
        form = forms.StudyPopulationForm(parent=epi_data.study)
        for field in form.CRITERION_FIELDS:
            queryset = form.fields[field].queryset
            assert epi_data.inclusion in queryset
            assert other_assessment_data["criteria"] not in queryset

        data = study_population_data(
            epi_data, inclusion_criteria=[other_assessment_data["criteria"].id]
        )
        form = forms.StudyPopulationForm(data, parent=epi_data.study)
        assert not form.is_valid()
        assert "inclusion_criteria" in form.errors

    def test_helper_create(self, epi_data):
        form = forms.StudyPopulationForm(parent=epi_data.study)
        assert_helper(form.helper, form.CREATE_LEGEND, epi_data.study.get_absolute_url())
        html = render_crispy_form(form)
        assert reverse("epi:studycriteria_create", args=(epi_data.assessment.id,)) in html

    def test_helper_update(self, epi_data):
        form = forms.StudyPopulationForm(instance=epi_data.study_population)
        assert_helper(
            form.helper,
            f"Update {epi_data.study_population}",
            epi_data.study_population.get_absolute_url(),
        )
        assert form.helper.kwargs["help_text"] == form.UPDATE_HELP_TEXT


@pytest.mark.django_db
class TestSelectorForms:
    @pytest.mark.parametrize(
        ("form_class", "parent", "item", "url_name"),
        [
            ("StudyPopulationSelectorForm", "study", "study_population", "epi:sp_create"),
            ("ExposureSelectorForm", "study_population", "exposure", "epi:exp_create"),
            ("OutcomeSelectorForm", "study_population", "outcome", "epi:outcome_create"),
            (
                "ComparisonSetByStudyPopulationSelectorForm",
                "study_population",
                "comparison_set",
                "epi:cs_create",
            ),
            ("ResultSelectorForm", "outcome", "result", "epi:result_create"),
        ],
    )
    def test_selector(self, epi_data, form_class, parent, item, url_name):
        Form = getattr(forms, form_class)
        parent_obj = getattr(epi_data, parent)
        selected = getattr(epi_data, item)
        form = Form({"selector": selected.id}, parent=parent_obj)
        assert form.is_valid(), form.errors
        assert (
            form.get_success_url()
            == f"{reverse(url_name, args=(parent_obj.id,))}?initial={selected.id}"
        )
        assert form.get_cancel_url() == parent_obj.get_absolute_url()
        assert list(form.fields["selector"].queryset) == [selected]
        assert isinstance(form.helper, BaseFormHelper)

    @pytest.mark.parametrize(
        ("form_class", "parent", "other"),
        [
            ("StudyPopulationSelectorForm", "study", "study_population"),
            ("ExposureSelectorForm", "study_population", "exposure"),
            ("OutcomeSelectorForm", "study_population", "outcome"),
            ("ComparisonSetByStudyPopulationSelectorForm", "study_population", "comparison_set"),
        ],
    )
    def test_selector_other_parent_invalid(
        self, epi_data, other_assessment_data, form_class, parent, other
    ):
        Form = getattr(forms, form_class)
        other_obj = other_assessment_data[other]
        form = Form({"selector": other_obj.id}, parent=getattr(epi_data, parent))
        assert not form.is_valid()
        assert "selector" in form.errors

    def test_result_selector_other_parent_invalid(self, epi_data):
        other_outcome = baker.make(
            "epi.Outcome",
            assessment=epi_data.assessment,
            study_population=epi_data.study_population,
        )
        form = forms.ResultSelectorForm({"selector": epi_data.result.id}, parent=other_outcome)
        assert not form.is_valid()
        assert "selector" in form.errors

    def test_comparison_set_by_outcome(self, epi_data):
        cs = baker.make("epi.ComparisonSet", outcome=epi_data.outcome, study_population=None)
        form = forms.ComparisonSetByOutcomeSelectorForm(
            {"selector": cs.id}, parent=epi_data.outcome
        )
        assert form.is_valid(), form.errors
        assert list(form.fields["selector"].queryset) == [cs]
        assert form.get_success_url() == (
            f"{reverse('epi:cs_outcome_create', args=(epi_data.outcome.id,))}?initial={cs.id}"
        )

        # study-population comparison sets are not offered for outcomes
        form = forms.ComparisonSetByOutcomeSelectorForm(
            {"selector": epi_data.comparison_set.id}, parent=epi_data.outcome
        )
        assert not form.is_valid()


@pytest.mark.django_db
class TestExposureForm:
    def test_create(self, epi_data):
        form = forms.ExposureForm(exposure_data(epi_data), parent=epi_data.study_population)
        assert form.is_valid(), form.errors
        exposure = form.save()
        assert exposure.study_population == epi_data.study_population
        assert exposure.oral is True
        assert exposure.inhalation is False
        assert exposure.dtxsid == epi_data.dsstox
        assert exposure.metric_units == epi_data.units

    def test_dtxsid_optional(self, epi_data):
        data = exposure_data(epi_data, dtxsid="")
        form = forms.ExposureForm(data, parent=epi_data.study_population)
        assert form.is_valid(), form.errors
        assert form.save().dtxsid is None

    def test_update(self, epi_data):
        data = exposure_data(epi_data, name="Renamed", inhalation="on", oral="")
        form = forms.ExposureForm(data, instance=epi_data.exposure)
        assert form.is_valid(), form.errors
        form.save()
        epi_data.exposure.refresh_from_db()
        assert epi_data.exposure.name == "Renamed"
        assert epi_data.exposure.inhalation is True
        assert epi_data.exposure.oral is False

    def test_required(self, epi_data):
        form = forms.ExposureForm({}, parent=epi_data.study_population)
        assert not form.is_valid()
        assert {"name", "metric", "metric_units", "metric_description", "analytical_method"} <= set(
            form.errors
        )

    def test_text_widgets(self, epi_data):
        form = forms.ExposureForm(parent=epi_data.study_population)
        for field in ["measured", "metric", "age_of_exposure"]:
            assert form.fields[field].widget.filters["field"] == field

    def test_helper_create(self, epi_data):
        form = forms.ExposureForm(parent=epi_data.study_population)
        assert_helper(
            form.helper, "Create new exposure", epi_data.study_population.get_absolute_url()
        )
        assert form.helper.form_id == "exposure-form"
        html = render_crispy_form(form)
        assert "Exposure Route(s)" in html
        assert reverse("assessment:dtxsid_create") in html
        assert reverse("assessment:dose_units_create", args=(epi_data.assessment.id,)) in html

    def test_helper_update(self, epi_data):
        form = forms.ExposureForm(instance=epi_data.exposure)
        assert_helper(
            form.helper, f"Update {epi_data.exposure}", epi_data.exposure.get_absolute_url()
        )
        assert form.helper.kwargs["help_text"] == form.HELP_TEXT_UPDATE


@pytest.mark.django_db
class TestOutcomeForm:
    def test_create(self, epi_data):
        form = forms.OutcomeForm(
            outcome_data(epi_data),
            parent=epi_data.study_population,
            assessment=epi_data.assessment,
        )
        assert form.is_valid(), form.errors
        outcome = form.save()
        assert outcome.assessment == epi_data.assessment
        assert outcome.study_population == epi_data.study_population
        assert list(outcome.effects.all()) == [epi_data.effect_tag]

    def test_update(self, epi_data):
        form = forms.OutcomeForm(outcome_data(epi_data, name="Renamed"), instance=epi_data.outcome)
        assert form.is_valid(), form.errors
        form.save()
        epi_data.outcome.refresh_from_db()
        assert epi_data.outcome.name == "Renamed"
        assert epi_data.outcome.study_population == epi_data.study_population

    def test_required(self, epi_data):
        form = forms.OutcomeForm(
            {}, parent=epi_data.study_population, assessment=epi_data.assessment
        )
        assert not form.is_valid()
        assert {"name", "diagnostic"} <= set(form.errors)

    def test_invalid_diagnostic(self, epi_data):
        data = outcome_data(epi_data, diagnostic=999)
        form = forms.OutcomeForm(
            data, parent=epi_data.study_population, assessment=epi_data.assessment
        )
        assert not form.is_valid()
        assert "diagnostic" in form.errors

    def test_summary_label(self, epi_data):
        form = forms.OutcomeForm(instance=epi_data.outcome)
        assert form.fields["summary"].label == "Comments"
        for field in ["name", "system", "effect", "effect_subtype", "age_of_measurement"]:
            assert form.fields[field].widget.filters["field"] == field

    def test_helper_create(self, epi_data):
        form = forms.OutcomeForm(parent=epi_data.study_population, assessment=epi_data.assessment)
        assert_helper(
            form.helper, "Create new outcome", epi_data.study_population.get_absolute_url()
        )
        html = render_crispy_form(form)
        assert reverse("assessment:effect_tag_create", args=(epi_data.assessment.id,)) in html

    def test_helper_update(self, epi_data):
        form = forms.OutcomeForm(instance=epi_data.outcome)
        assert_helper(
            form.helper, f"Update {epi_data.outcome}", epi_data.outcome.get_absolute_url()
        )
        assert form.helper.kwargs["help_text"] == form.HELP_TEXT_UPDATE


@pytest.mark.django_db
class TestComparisonSetForm:
    def test_create_for_study_population(self, epi_data):
        form = forms.ComparisonSet(comparison_set_data(epi_data), parent=epi_data.study_population)
        assert form.is_valid(), form.errors
        cs = form.save()
        assert cs.study_population == epi_data.study_population
        assert cs.outcome is None
        assert cs.exposure == epi_data.exposure

    def test_create_for_outcome(self, epi_data):
        form = forms.ComparisonSet(comparison_set_data(epi_data), parent=epi_data.outcome)
        assert form.is_valid(), form.errors
        cs = form.save()
        assert cs.outcome == epi_data.outcome
        assert cs.study_population is None
        assert cs.exposure == epi_data.exposure

    def test_exposure_optional(self, epi_data):
        data = comparison_set_data(epi_data, exposure="")
        form = forms.ComparisonSet(data, parent=epi_data.study_population)
        assert form.is_valid(), form.errors
        assert form.save().exposure is None

    def test_required(self, epi_data):
        form = forms.ComparisonSet({}, parent=epi_data.study_population)
        assert not form.is_valid()
        assert "name" in form.errors

    def test_update(self, epi_data):
        data = comparison_set_data(epi_data, name="Renamed")
        form = forms.ComparisonSet(data, instance=epi_data.comparison_set)
        assert form.is_valid(), form.errors
        form.save()
        epi_data.comparison_set.refresh_from_db()
        assert epi_data.comparison_set.name == "Renamed"

    def test_update_outcome_comparison_set(self, epi_data):
        cs = baker.make("epi.ComparisonSet", outcome=epi_data.outcome, study_population=None)
        form = forms.ComparisonSet(instance=cs)
        assert list(form.fields["exposure"].queryset) == [epi_data.exposure]

    @pytest.mark.parametrize("parent", ["study_population", "outcome"])
    def test_exposure_limited_to_study_population(self, epi_data, other_assessment_data, parent):
        form = forms.ComparisonSet(parent=getattr(epi_data, parent))
        assert list(form.fields["exposure"].queryset) == [epi_data.exposure]

        data = comparison_set_data(epi_data, exposure=other_assessment_data["exposure"].id)
        form = forms.ComparisonSet(data, parent=getattr(epi_data, parent))
        assert not form.is_valid()
        assert "exposure" in form.errors

    def test_helper_create(self, epi_data):
        form = forms.ComparisonSet(parent=epi_data.study_population)
        assert_helper(
            form.helper,
            "Create new comparison set",
            epi_data.study_population.get_absolute_url(),
        )
        form = forms.ComparisonSet(parent=epi_data.outcome)
        assert form.helper.kwargs["cancel_url"] == epi_data.outcome.get_absolute_url()

    def test_helper_update(self, epi_data):
        form = forms.ComparisonSet(instance=epi_data.comparison_set)
        assert_helper(
            form.helper,
            f"Update {epi_data.comparison_set}",
            epi_data.study_population.get_absolute_url(),
        )
        assert form.helper.kwargs["help_text"] == form.HELP_TEXT_UPDATE

        cs = baker.make("epi.ComparisonSet", outcome=epi_data.outcome, study_population=None)
        assert forms.ComparisonSet(instance=cs).helper.kwargs["cancel_url"] == (
            epi_data.outcome.get_absolute_url()
        )


@pytest.mark.django_db
class TestGroupForms:
    def test_group_form_excludes(self):
        assert {"comparison_set", "group_id"}.isdisjoint(forms.GroupForm().fields)

    def test_group_form_required(self):
        form = forms.GroupForm({})
        assert not form.is_valid()
        assert "name" in form.errors

    def test_single_group_update(self, epi_data):
        ethnicity = baker.make("epi.Ethnicity", name="Ethnicity 2")
        data = group_row(name="Renamed", ethnicities=[ethnicity.id])
        form = forms.SingleGroupForm(data, instance=epi_data.group_1)
        assert form.is_valid(), form.errors
        form.save()
        epi_data.group_1.refresh_from_db()
        assert epi_data.group_1.name == "Renamed"
        assert list(epi_data.group_1.ethnicities.all()) == [ethnicity]

    def test_single_group_helper(self, epi_data):
        form = forms.SingleGroupForm(instance=epi_data.group_1)
        assert_helper(
            form.helper, f"Update {epi_data.group_1}", epi_data.group_1.get_absolute_url()
        )
        assert form.helper.kwargs["help_text"] == form.HELP_TEXT_UPDATE
        assert "Update" in render_crispy_form(form)


@pytest.mark.django_db
class TestGroupFormset:
    def test_create(self, epi_data):
        data = formset_data([group_row(name="A"), group_row(name="B", participant_n=5)])
        formset = forms.GroupFormset(data=data, queryset=models.Group.objects.none())
        assert formset.is_valid(), formset.errors
        groups = formset.save(commit=False)
        assert [g.name for g in groups] == ["A", "B"]

    def test_at_least_one_group(self):
        formset = forms.GroupFormset(data=formset_data([]), queryset=models.Group.objects.none())
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["At least one group is required."]

    def test_blank_form_not_counted(self):
        formset = forms.BlankGroupFormset(
            data=formset_data([{"sex": constants.Sex.U}]), queryset=models.Group.objects.none()
        )
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["At least one group is required."]

    def test_invalid_form_not_counted(self):
        formset = forms.GroupFormset(
            data=formset_data([group_row(name="")]), queryset=models.Group.objects.none()
        )
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["At least one group is required."]
        assert "name" in formset.errors[0]

    def test_update_and_delete(self, epi_data):
        qs = models.Group.objects.filter(comparison_set=epi_data.comparison_set).order_by("id")
        data = formset_data(
            [
                group_row(id=epi_data.group_1.id, name="Renamed"),
                group_row(id=epi_data.group_2.id, DELETE="on"),
                group_row(name="Added"),
            ],
            initial=2,
        )
        formset = forms.GroupFormset(data=data, queryset=qs)
        assert formset.is_valid(), formset.errors
        for i, form in enumerate(formset.forms):
            form.instance.comparison_set = epi_data.comparison_set
            form.instance.group_id = i
        formset.save()
        names = set(epi_data.comparison_set.groups.values_list("name", flat=True))
        assert names == {"Renamed", "Added"}

    def test_blank_formset(self):
        formset = forms.BlankGroupFormset(queryset=models.Group.objects.none())
        assert len(formset.forms) == 1
        assert "DELETE" not in formset.forms[0].fields

    def test_numerical_descriptions(self, epi_data):
        qs = epi_data.group_1.descriptions.all()
        row = {
            "id": epi_data.description.id,
            "description": "Age",
            "mean": 41,
            "mean_type": constants.GroupMeanType.MEAN,
            "variance": 5,
            "variance_type": constants.GroupVarianceType.SD,
            "lower": "",
            "lower_type": constants.LowerLimit.NONE,
            "upper": "",
            "upper_type": constants.UpperLimit.NONE,
        }
        new = {k: v for k, v in row.items() if k != "id"} | {"description": "Weight"}
        formset = forms.GroupNumericalDescriptionsFormset(
            data=formset_data([row, new], initial=1), queryset=qs
        )
        assert formset.is_valid(), formset.errors
        for form in formset.forms:
            form.instance.group = epi_data.group_1
        formset.save()
        assert dict(
            epi_data.group_1.descriptions.order_by("id").values_list("description", "mean")
        ) == {"Age": 41, "Weight": 41}

    def test_numerical_descriptions_required(self, epi_data):
        row = {"description": "", "mean": 1}
        formset = forms.GroupNumericalDescriptionsFormset(
            data=formset_data([row]), queryset=epi_data.group_1.descriptions.none()
        )
        assert not formset.is_valid()
        assert "description" in formset.errors[0]


@pytest.mark.django_db
class TestCentralTendencyFormset:
    def row(self, **kw):
        row = {
            "estimate": 1,
            "estimate_type": constants.EstimateType.MEAN,
            "variance": "",
            "variance_type": constants.VarianceType.NONE,
            "lower_ci": "",
            "upper_ci": "",
            "lower_range": "",
            "upper_range": "",
            "description": "",
        }
        row.update(kw)
        return row

    def test_create(self, epi_data):
        formset = forms.CentralTendencyFormset(
            data=formset_data([self.row(), self.row(estimate=2)]),
            queryset=models.CentralTendency.objects.none(),
        )
        assert formset.is_valid(), formset.errors
        for form in formset.forms:
            form.instance.exposure = epi_data.exposure
        formset.save()
        assert epi_data.exposure.central_tendencies.count() == 3

    def test_at_least_one(self):
        formset = forms.CentralTendencyFormset(
            data=formset_data([]), queryset=models.CentralTendency.objects.none()
        )
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["At least one central tendency is required."]

    def test_blank_formset(self):
        formset = forms.BlankCentralTendencyFormset(queryset=models.CentralTendency.objects.none())
        assert len(formset.forms) == 1
        assert "DELETE" not in formset.forms[0].fields

        data = formset_data([{"estimate_type": constants.EstimateType.NONE}])
        formset = forms.BlankCentralTendencyFormset(
            data=data, queryset=models.CentralTendency.objects.none()
        )
        assert not formset.is_valid()

    def test_update(self, epi_data):
        data = formset_data([self.row(id=epi_data.central_tendency.id, estimate=9)], initial=1)
        formset = forms.CentralTendencyFormset(
            data=data, queryset=epi_data.exposure.central_tendencies.all()
        )
        assert formset.is_valid(), formset.errors
        formset.save()
        epi_data.central_tendency.refresh_from_db()
        assert epi_data.central_tendency.estimate == 9

    def test_form_fields(self):
        assert "exposure" not in forms.CentralTendencyForm().fields


@pytest.mark.django_db
class TestResultForm:
    def test_create(self, epi_data):
        form = forms.ResultForm(result_data(epi_data), parent=epi_data.outcome)
        assert form.is_valid(), form.errors
        result = form.save()
        assert result.outcome == epi_data.outcome
        assert result.comparison_set == epi_data.comparison_set
        assert result.metric == epi_data.metric
        assert list(result.resulttags.all()) == [epi_data.effect_tag]
        assert [
            (rf.adjustment_factor, rf.included_in_final_model) for rf in result.resfactors.all()
        ] == [(epi_data.adjustment_factor, True)]

    def test_factors_applied_and_considered(self, epi_data):
        other = baker.make(
            "epi.AdjustmentFactor", assessment=epi_data.assessment, description="BMI"
        )
        extra = baker.make(
            "epi.AdjustmentFactor", assessment=epi_data.assessment, description="Sex"
        )
        data = result_data(
            epi_data,
            factors_applied=[epi_data.adjustment_factor.id, other.id],
            # applied factors are not duplicated as considered
            factors_considered=[other.id, extra.id],
        )
        form = forms.ResultForm(data, parent=epi_data.outcome)
        assert form.is_valid(), form.errors
        result = form.save()
        assert {
            rf.adjustment_factor_id: rf.included_in_final_model for rf in result.resfactors.all()
        } == {epi_data.adjustment_factor.id: True, other.id: True, extra.id: False}
        assert set(result.factors_applied) == {epi_data.adjustment_factor, other}
        assert set(result.factors_considered) == {extra}

    def test_save_no_commit_skips_factors(self, epi_data):
        form = forms.ResultForm(result_data(epi_data), parent=epi_data.outcome)
        assert form.is_valid(), form.errors
        result = form.save(commit=False)
        assert result.pk is None

    def test_update_replaces_factors(self, epi_data):
        new = baker.make("epi.AdjustmentFactor", assessment=epi_data.assessment, description="BMI")
        data = result_data(
            epi_data,
            name="Renamed",
            factors_applied=[],
            factors_considered=[new.id],
        )
        form = forms.ResultForm(data, instance=epi_data.result)
        assert form.is_valid(), form.errors
        form.save()
        epi_data.result.refresh_from_db()
        assert epi_data.result.name == "Renamed"
        assert [
            (rf.adjustment_factor, rf.included_in_final_model)
            for rf in epi_data.result.resfactors.all()
        ] == [(new, False)]

    def test_update_initial(self, epi_data):
        form = forms.ResultForm(instance=epi_data.result)
        assert list(form.fields["factors_applied"].initial) == [epi_data.adjustment_factor]
        assert list(form.fields["factors_considered"].initial) == []

    def test_required(self, epi_data):
        form = forms.ResultForm({}, parent=epi_data.outcome)
        assert not form.is_valid()
        assert {"name", "comparison_set", "metric"} <= set(form.errors)

    def test_comments_last(self, epi_data):
        form = forms.ResultForm(parent=epi_data.outcome)
        assert list(form.fields)[-1] == "comments"

    def test_comparison_set_queryset(self, epi_data, other_assessment_data):
        outcome_cs = baker.make(
            "epi.ComparisonSet", outcome=epi_data.outcome, study_population=None
        )
        other_outcome_cs = baker.make(
            "epi.ComparisonSet",
            outcome=baker.make(
                "epi.Outcome",
                assessment=epi_data.assessment,
                study_population=epi_data.study_population,
            ),
            study_population=None,
        )
        form = forms.ResultForm(parent=epi_data.outcome)
        queryset = form.fields["comparison_set"].queryset
        assert set(queryset) == {epi_data.comparison_set, outcome_cs}
        assert other_outcome_cs not in queryset
        assert other_assessment_data["comparison_set"] not in queryset

    def test_adjustment_factors_limited_to_assessment(self, epi_data, other_assessment_data):
        form = forms.ResultForm(parent=epi_data.outcome)
        for field in form.ADJUSTMENT_FIELDS:
            queryset = form.fields[field].queryset
            assert epi_data.adjustment_factor in queryset
            assert other_assessment_data["factor"] not in queryset

        data = result_data(epi_data, factors_applied=[other_assessment_data["factor"].id])
        form = forms.ResultForm(data, parent=epi_data.outcome)
        assert not form.is_valid()
        assert "factors_applied" in form.errors

    def test_helper_create(self, epi_data):
        form = forms.ResultForm(parent=epi_data.outcome)
        assert_helper(form.helper, "Create new set of results", epi_data.outcome.get_absolute_url())
        html = render_crispy_form(form)
        assert reverse("assessment:effect_tag_create", args=(epi_data.assessment.id,)) in html
        assert reverse("epi:adjustmentfactor_create", args=(epi_data.assessment.id,)) in html

    def test_helper_update(self, epi_data):
        form = forms.ResultForm(instance=epi_data.result)
        assert_helper(form.helper, f"Update {epi_data.result}", epi_data.result.get_absolute_url())
        assert form.helper.kwargs["help_text"] == form.HELP_TEXT_UPDATE

    def test_update_form_disables_comparison_set(self, epi_data):
        form = forms.ResultUpdateForm(instance=epi_data.result)
        assert form.fields["comparison_set"].widget.attrs["disabled"] is True
        assert (
            "disabled"
            not in forms.ResultForm(instance=epi_data.result).fields["comparison_set"].widget.attrs
        )

        form = forms.ResultUpdateForm(
            result_data(epi_data, name="Renamed"), instance=epi_data.result
        )
        assert form.is_valid(), form.errors


@pytest.mark.django_db
class TestGroupResultForm:
    def kwargs(self, d):
        return {"study_population": d.study_population, "outcome": d.outcome, "result": d.result}

    def test_valid(self, epi_data):
        data = group_result_row(epi_data.group_1)
        form = forms.GroupResultForm(data, **self.kwargs(epi_data))
        assert form.is_valid(), form.errors
        assert form.instance.result == epi_data.result
        assert form.cleaned_data["group"] == epi_data.group_1

    def test_without_result(self, epi_data):
        form = forms.GroupResultForm(
            group_result_row(epi_data.group_1),
            study_population=epi_data.study_population,
            outcome=epi_data.outcome,
        )
        assert form.is_valid(), form.errors
        assert form.instance.result_id is None

    def test_required(self, epi_data):
        form = forms.GroupResultForm({}, **self.kwargs(epi_data))
        assert not form.is_valid()
        assert {"group", "main_finding_support"} <= set(form.errors)

    @pytest.mark.parametrize("field", ["p_value", "n"])
    def test_invalid_values(self, epi_data, field):
        data = group_result_row(epi_data.group_1, **{field: -1 if field == "n" else 2})
        form = forms.GroupResultForm(data, **self.kwargs(epi_data))
        assert not form.is_valid()
        assert field in form.errors

    def test_group_queryset(self, epi_data, other_assessment_data):
        outcome_cs = baker.make(
            "epi.ComparisonSet", outcome=epi_data.outcome, study_population=None
        )
        outcome_group = baker.make("epi.Group", comparison_set=outcome_cs, group_id=0, name="O")
        other_group = baker.make(
            "epi.Group", comparison_set=other_assessment_data["comparison_set"], group_id=0
        )
        form = forms.GroupResultForm(**self.kwargs(epi_data))
        queryset = form.fields["group"].queryset
        assert set(queryset) == {epi_data.group_1, epi_data.group_2, outcome_group}
        assert other_group not in queryset

        data = group_result_row(other_group)
        form = forms.GroupResultForm(data, **self.kwargs(epi_data))
        assert not form.is_valid()
        assert "group" in form.errors

    def test_helper_and_widget_label(self, epi_data):
        form = forms.GroupResultForm(**self.kwargs(epi_data))
        helper = form.helper
        assert helper.form_tag is False
        assert form.fields["group"].widget.attrs["class"] == "groupField"
        assert form.fields["group"].widget.attrs["style"] == "display: none;"
        assert form.fields["n"].widget.attrs["class"] == "nField"

        html = render_crispy_form(form)
        assert f"{epi_data.comparison_set} - {epi_data.group_1.name}" in html
        assert f"{epi_data.comparison_set} - {epi_data.group_2.name}" in html


@pytest.mark.django_db
class TestGroupResultFormset:
    def kwargs(self, d, result=True):
        kw = {"study_population": d.study_population, "outcome": d.outcome}
        if result:
            kw["result"] = d.result
        return kw

    def formset(self, d, rows, **kw):
        extra = {"queryset": models.GroupResult.objects.none(), **kw}
        data = formset_data(rows)
        data["comparison_set"] = d.comparison_set.id
        return forms.GroupResultFormset(data=data, **extra)

    def test_create(self, epi_data):
        rows = [
            group_result_row(epi_data.group_1),
            group_result_row(epi_data.group_2, is_main_finding="on"),
        ]
        formset = self.formset(epi_data, rows, **self.kwargs(epi_data, result=False))
        assert formset.is_valid(), formset.errors
        for form in formset.forms:
            form.instance.result = epi_data.result
        instances = formset.save(commit=False)
        assert [(i.group, i.is_main_finding) for i in instances] == [
            (epi_data.group_1, False),
            (epi_data.group_2, True),
        ]

    def test_update_uses_result_comparison_set(self, epi_data):
        data = formset_data(
            [
                group_result_row(
                    epi_data.group_1, id=epi_data.group_results[0].id, estimate=3, p_value=0.5
                ),
                group_result_row(epi_data.group_2, id=epi_data.group_results[1].id),
            ],
            initial=2,
        )
        formset = forms.GroupResultFormset(
            data=data, queryset=epi_data.result.results.all(), **self.kwargs(epi_data)
        )
        assert formset.is_valid(), formset.errors
        formset.save()
        assert models.GroupResult.objects.get(id=epi_data.group_results[0].id).estimate == 3

    def test_at_least_one_group(self, epi_data):
        formset = self.formset(epi_data, [], **self.kwargs(epi_data))
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["At least one group is required."]

    def test_blank_form_not_counted(self, epi_data):
        formset = forms.BlankGroupResultFormset(
            data=formset_data([{}]),
            queryset=models.GroupResult.objects.none(),
            **self.kwargs(epi_data),
        )
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["At least one group is required."]

    def test_one_main_finding(self, epi_data):
        rows = [
            group_result_row(epi_data.group_1, is_main_finding="on"),
            group_result_row(epi_data.group_2, is_main_finding="on"),
        ]
        formset = self.formset(epi_data, rows, **self.kwargs(epi_data, result=False))
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["Only one-group can be the main-finding."]

    def test_missing_groups(self, epi_data):
        rows = [group_result_row(epi_data.group_1)]
        formset = self.formset(epi_data, rows, **self.kwargs(epi_data, result=False))
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["Missing group(s) in this comparison set"]

        formset = self.formset(epi_data, rows, **self.kwargs(epi_data))
        assert formset.non_form_errors() == ["Missing group(s) in this comparison set"]

    def test_groups_from_other_comparison_set(self, epi_data):
        cs = baker.make(
            "epi.ComparisonSet", study_population=epi_data.study_population, outcome=None
        )
        group = baker.make("epi.Group", comparison_set=cs, group_id=0, name="Other")
        rows = [group_result_row(epi_data.group_1), group_result_row(group)]
        formset = self.formset(epi_data, rows, **self.kwargs(epi_data, result=False))
        assert not formset.is_valid()
        assert formset.non_form_errors() == ["Missing group(s) in this comparison set"]

    def test_invalid_form_exits_early(self, epi_data):
        rows = [
            group_result_row(epi_data.group_1),
            group_result_row(epi_data.group_2, p_value=2),
        ]
        formset = self.formset(epi_data, rows, **self.kwargs(epi_data, result=False))
        assert not formset.is_valid()
        assert formset.non_form_errors() == []
        assert "p_value" in formset.errors[1]

    def test_unparseable_comparison_set(self, epi_data):
        data = formset_data([group_result_row(epi_data.group_1)])
        data["comparison_set"] = "abc"
        formset = forms.GroupResultFormset(
            data=data,
            queryset=models.GroupResult.objects.none(),
            **self.kwargs(epi_data, result=False),
        )
        assert formset.is_valid() is True

    def test_blank_formset(self, epi_data):
        formset = forms.BlankGroupResultFormset(
            queryset=models.GroupResult.objects.none(), **self.kwargs(epi_data, result=False)
        )
        assert len(formset.forms) == 1
        assert formset.result is None
        form = formset.forms[0]
        assert set(form.fields["group"].queryset) == {epi_data.group_1, epi_data.group_2}
