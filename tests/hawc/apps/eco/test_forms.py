import pytest
from model_bakery import baker

from hawc.apps.common.forms import BaseFormHelper
from hawc.apps.eco import forms


@pytest.mark.django_db
class TestDesignForm:
    def test_create_helper(self, eco_data):
        form = forms.DesignForm(parent=eco_data.study)
        assert form.instance.study == eco_data.study
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["cancel_url"] == eco_data.study.get_absolute_url()
        assert helper.kwargs["submit_text"] == "Next"
        assert helper.form_tag is True

    def test_update_helper(self, eco_data):
        form = forms.DesignForm(instance=eco_data.design)
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.form_tag is False

    def test_valid(self, eco_data):
        vocab = eco_data.vocab
        data = {
            "name": "New design",
            "design": vocab.design_type.id,
            "study_setting": vocab.setting.id,
            "countries": [eco_data.country.id],
            "habitats": [vocab.habitat.id],
            "climates": [vocab.climate.id],
        }
        form = forms.DesignForm(data, parent=eco_data.study)
        assert form.is_valid(), form.errors
        design = form.save()
        assert design.study == eco_data.study


@pytest.mark.django_db
class TestCauseForm:
    def test_helper(self, eco_data):
        form = forms.CauseForm(parent=eco_data.design)
        assert form.instance.study == eco_data.study
        assert form.prefix == "cause-new"
        assert isinstance(form.helper, BaseFormHelper)
        assert "term list" in form.fields["term"].help_text

    def test_prefix_from_instance(self, eco_data):
        form = forms.CauseForm(instance=eco_data.cause)
        assert form.prefix == f"cause-{eco_data.cause.pk}"

    def test_valid(self, eco_data):
        data = {
            "cause-new-name": "cause",
            "cause-new-term": eco_data.terms.child.id,
            "cause-new-level": "level",
            "cause-new-duration": "10 days",
        }
        form = forms.CauseForm(data, parent=eco_data.design)
        assert form.is_valid(), form.errors
        assert form.save().study == eco_data.study


@pytest.mark.django_db
class TestEffectForm:
    def test_helper(self, eco_data):
        form = forms.EffectForm(parent=eco_data.design)
        assert form.instance.study == eco_data.study
        assert form.prefix == "effect-new"
        assert isinstance(form.helper, BaseFormHelper)
        assert "term list" in form.fields["term"].help_text

    def test_prefix_from_instance(self, eco_data):
        form = forms.EffectForm(instance=eco_data.effect)
        assert form.prefix == f"effect-{eco_data.effect.pk}"

    def test_valid(self, eco_data):
        data = {
            "effect-new-name": "effect",
            "effect-new-term": eco_data.terms.other.id,
            "effect-new-units": "grams",
        }
        form = forms.EffectForm(data, parent=eco_data.design)
        assert form.is_valid(), form.errors
        assert form.save().study == eco_data.study


@pytest.mark.django_db
class TestResultForm:
    def test_helper(self, eco_data):
        form = forms.ResultForm(parent=eco_data.design)
        assert form.instance.design == eco_data.design
        assert form.prefix == "result-new"
        assert isinstance(form.helper, BaseFormHelper)

    def test_prefix_from_instance(self, eco_data):
        form = forms.ResultForm(instance=eco_data.result)
        assert form.prefix == f"result-{eco_data.result.pk}"

    def test_cause_effect_limited_to_study(self, eco_data):
        other_cause = baker.make("eco.Cause", term=eco_data.terms.child)
        other_effect = baker.make("eco.Effect", term=eco_data.terms.other)
        form = forms.ResultForm(parent=eco_data.design)
        assert list(form.fields["cause"].queryset) == [eco_data.cause]
        assert list(form.fields["effect"].queryset) == [eco_data.effect]
        assert other_cause not in form.fields["cause"].queryset
        assert other_effect not in form.fields["effect"].queryset

    def _data(self, eco_data, **kw):
        data = {
            "name": "result",
            "cause": eco_data.cause.id,
            "effect": eco_data.effect.id,
            "sort_order": 0,
            "relationship_direction": 0,
            "statistical_sig_type": eco_data.vocab.sig_type.id,
        }
        data.update(kw)
        return {f"result-new-{k}": v for k, v in data.items()}

    def test_valid(self, eco_data):
        form = forms.ResultForm(self._data(eco_data), parent=eco_data.design)
        assert form.is_valid(), form.errors
        assert form.save().design == eco_data.design

    @pytest.mark.parametrize("field", ["low_variability", "upper_variability"])
    def test_variability_required_with_bounds(self, eco_data, field):
        data = self._data(eco_data, **{field: 1.0})
        form = forms.ResultForm(data, parent=eco_data.design)
        assert form.is_valid() is False
        assert form.errors["variability"] == [forms.ResultForm.RESPONSE_VARIABILITY_REQ]

        data = self._data(eco_data, **{field: 1.0, "variability": eco_data.vocab.variability.id})
        form = forms.ResultForm(data, parent=eco_data.design)
        assert form.is_valid(), form.errors
