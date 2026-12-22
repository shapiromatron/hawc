import pytest
from model_bakery import baker

from hawc.apps.common.forms import BaseFormHelper
from hawc.apps.invitro import constants, forms, models


@pytest.fixture
def other_study(iv_data):
    return baker.make("study.Study", assessment=iv_data.assessment, in_vitro=True)


@pytest.mark.django_db
class TestIVChemicalForm:
    @pytest.fixture
    def data(self):
        return {
            "name": "Chemical 2",
            "cas": "50-00-0",
            "cas_notes": "notes",
            "source": "Sigma",
            "purity": ">98%",
            "dilution_storage_notes": "stored",
        }

    def test_create_helper(self, iv_data):
        form = forms.IVChemicalForm(parent=iv_data.study)
        assert form.instance.study == iv_data.study
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == "Create new experimental chemical"
        assert helper.kwargs["cancel_url"] == iv_data.study.get_absolute_url()

    def test_update_helper(self, iv_data):
        form = forms.IVChemicalForm(instance=iv_data.chemical)
        helper = form.helper
        assert helper.kwargs["legend_text"] == "Update Bisphenol A"
        assert helper.kwargs["cancel_url"] == iv_data.chemical.get_absolute_url()

    def test_valid(self, iv_data, data):
        form = forms.IVChemicalForm(data, parent=iv_data.study)
        assert form.is_valid(), form.errors
        chemical = form.save()
        assert chemical.study == iv_data.study
        assert chemical.cas_inferred is False

    def test_invalid(self, iv_data):
        form = forms.IVChemicalForm({}, parent=iv_data.study)
        assert not form.is_valid()
        assert {"name", "cas_notes", "source", "purity", "dilution_storage_notes"} <= set(
            form.errors
        )


@pytest.mark.django_db
class TestIVCellTypeForm:
    @pytest.fixture
    def data(self):
        return {
            "species": "mouse",
            "strain": "C57BL/6",
            "sex": constants.Sex.M,
            "cell_type": "hepatocyte",
            "culture_type": constants.CultureType.PC,
            "tissue": "liver",
            "source": "isolated",
        }

    def test_create_helper(self, iv_data):
        form = forms.IVCellTypeForm(parent=iv_data.study)
        assert form.instance.study == iv_data.study
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == "Create new cell type"
        assert helper.kwargs["cancel_url"] == iv_data.study.get_absolute_url()

    def test_update_helper(self, iv_data):
        form = forms.IVCellTypeForm(instance=iv_data.cell_type)
        helper = form.helper
        assert helper.kwargs["legend_text"] == "Update HeLa human cervix"
        assert helper.kwargs["cancel_url"] == iv_data.cell_type.get_absolute_url()

    def test_valid(self, iv_data, data):
        form = forms.IVCellTypeForm(data, parent=iv_data.study)
        assert form.is_valid(), form.errors
        assert form.save().study == iv_data.study

    def test_invalid(self, iv_data):
        form = forms.IVCellTypeForm({}, parent=iv_data.study)
        assert not form.is_valid()
        assert {"species", "sex", "cell_type", "culture_type", "tissue"} <= set(form.errors)


@pytest.mark.django_db
class TestIVExperimentForm:
    @pytest.fixture
    def data(self, iv_data):
        return {
            "name": "Experiment 2",
            "cell_type": iv_data.cell_type.id,
            "transfection": "none",
            "metabolic_activation": constants.MetabolicActivation.NA,
            "serum": "5% FBS",
            "positive_control": "E2",
            "negative_control": "-",
            "vehicle_control": "DMSO",
            "dose_units": iv_data.dose_units.id,
        }

    def test_create_helper(self, iv_data):
        form = forms.IVExperimentForm(parent=iv_data.study)
        assert form.instance.study == iv_data.study
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == "Create new experiment"
        assert helper.kwargs["cancel_url"] == iv_data.study.get_absolute_url()

    def test_update_helper(self, iv_data):
        form = forms.IVExperimentForm(instance=iv_data.experiment)
        helper = form.helper
        assert helper.kwargs["legend_text"] == "Update Experiment 1"
        assert helper.kwargs["cancel_url"] == iv_data.experiment.get_absolute_url()

    def test_cell_type_choices_limited_to_study(self, iv_data, other_study):
        other = baker.make("invitro.IVCellType", study=other_study, sex="m", culture_type="pc")
        form = forms.IVExperimentForm(parent=iv_data.study)
        assert list(form.fields["cell_type"].queryset) == [iv_data.cell_type]
        assert other not in form.fields["cell_type"].queryset

    def test_valid(self, iv_data, data):
        form = forms.IVExperimentForm(data, parent=iv_data.study)
        assert form.is_valid(), form.errors
        assert form.save().study == iv_data.study

    def test_cell_type_from_other_study_invalid(self, iv_data, other_study, data):
        other = baker.make("invitro.IVCellType", study=other_study, sex="m", culture_type="pc")
        data["cell_type"] = other.id
        form = forms.IVExperimentForm(data, parent=iv_data.study)
        assert not form.is_valid()
        assert "cell_type" in form.errors


class TestCategoryModelChoice:
    def test_label_from_instance(self):
        class Obj:
            choice_label = ". label"

        assert forms.CategoryModelChoice(queryset=None).label_from_instance(Obj()) == ". label"


@pytest.mark.django_db
class TestOELWidget:
    def test_default_choices_new(self, iv_data):
        widget = forms.OELWidget()
        widget.set_default_choices(models.IVEndpoint())
        assert widget.choices == [(-999, "---")]

    def test_default_choices_existing(self, iv_data):
        widget = forms.OELWidget()
        widget.set_default_choices(iv_data.endpoint)
        assert widget.choices == [(-999, "---"), (0, 0.0), (1, 10.0), (2, 100.0)]


@pytest.mark.django_db
class TestIVEndpointForm:
    @pytest.fixture
    def data(self, iv_data):
        return {
            "name": "Endpoint 2",
            "chemical": iv_data.chemical.id,
            "category": iv_data.category.id,
            "assay_type": "ELISA",
            "short_description": "description",
            "effect": "viability",
            "data_type": constants.DataType.CONTINUOUS,
            "variance_type": constants.VarianceType.SD,
            "response_units": "%",
            "observation_time_units": constants.ObservationTimeUnits.HR,
            "NOEL": -999,
            "LOEL": -999,
            "monotonicity": constants.Monotonicity.NR,
            "overall_pattern": constants.OverallPattern.NA,
            "trend_test": constants.TrendTestResult.NR,
            "additional_fields": "{}",
            "effects": [iv_data.effect_tag.id],
        }

    def test_create_helper(self, iv_data):
        form = forms.IVEndpointForm(parent=iv_data.experiment, assessment=iv_data.assessment)
        assert form.instance.experiment == iv_data.experiment
        assert form.instance.assessment == iv_data.assessment
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == "Create new endpoint"
        assert helper.kwargs["cancel_url"] == iv_data.experiment.get_absolute_url()

    def test_update_helper(self, iv_data):
        form = forms.IVEndpointForm(instance=iv_data.endpoint)
        helper = form.helper
        assert helper.kwargs["legend_text"] == "Update Endpoint 1"
        assert helper.kwargs["cancel_url"] == iv_data.endpoint.get_absolute_url()

    def test_field_setup(self, iv_data):
        form = forms.IVEndpointForm(instance=iv_data.endpoint)
        assert form.fields["NOEL"].widget.choices[0] == (-999, "---")
        assert len(form.fields["LOEL"].widget.choices) == 4
        assert list(form.fields["chemical"].queryset) == [iv_data.chemical]
        assert list(form.fields["category"].queryset) == [iv_data.category]
        assert (
            form.fields["effects"].help_text == "Tags used to help categorize effect description."
        )

    def test_valid(self, iv_data, data):
        form = forms.IVEndpointForm(data, parent=iv_data.experiment, assessment=iv_data.assessment)
        assert form.is_valid(), form.errors
        endpoint = form.save()
        assert endpoint.assessment == iv_data.assessment
        assert endpoint.experiment == iv_data.experiment

    @pytest.mark.parametrize("value", ["{not json", '{"x": NaN}', '{"x": 1e999}'])
    def test_invalid_json(self, iv_data, data, value):
        data["additional_fields"] = value
        form = forms.IVEndpointForm(data, parent=iv_data.experiment, assessment=iv_data.assessment)
        assert not form.is_valid()
        assert form.errors["additional_fields"] == ["Must be valid JSON."]

    def test_chemical_from_other_study_invalid(self, iv_data, other_study, data):
        other = baker.make("invitro.IVChemical", study=other_study)
        data["chemical"] = other.id
        form = forms.IVEndpointForm(data, parent=iv_data.experiment, assessment=iv_data.assessment)
        assert not form.is_valid()
        assert "chemical" in form.errors


@pytest.mark.django_db
class TestEndpointGroupFormset:
    def test_form_excludes_fields(self):
        form = forms.IVEndpointGroupForm()
        assert "endpoint" not in form.fields
        assert "dose_group_id" not in form.fields
        assert form.fields["dose"].widget.attrs["class"] == "doses"

    def test_formsets_extra(self, iv_data):
        qs = models.IVEndpointGroup.objects.filter(endpoint=iv_data.endpoint)
        assert len(forms.IVEndpointGroupFormset(queryset=qs).forms) == 3
        assert len(forms.BlankIVEndpointGroupFormset(queryset=qs).forms) == 4


@pytest.mark.django_db
class TestBenchmarkFormset:
    def test_inline(self, iv_data):
        formset = forms.IVBenchmarkFormset(instance=iv_data.endpoint)
        assert len(formset.forms) == 2  # existing + one extra
        assert "endpoint" in formset.forms[0].fields
