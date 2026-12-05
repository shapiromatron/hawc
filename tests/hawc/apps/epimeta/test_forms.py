import pytest
from model_bakery import baker

from hawc.apps.common.forms import BaseFormHelper
from hawc.apps.epimeta import constants, forms, models


def protocol_data(meta_data, **kw) -> dict:
    data = {
        "name": "Protocol 2",
        "protocol_type": constants.MetaProtocol.POOLED,
        "lit_search_strategy": constants.MetaLitSearch.OTHER,
        "lit_search_notes": "notes",
        "lit_search_start_date": "2001-01-01",
        "lit_search_end_date": "2002-01-01",
        "total_references": 50,
        "total_studies_identified": 5,
        "inclusion_criteria": [meta_data.inclusion.id],
        "exclusion_criteria": [meta_data.exclusion.id],
        "notes": "",
    }
    return data | kw


def result_data(meta_data, **kw) -> dict:
    data = {
        "label": "Result 2",
        "data_location": "Table 1",
        "health_outcome": "cancer",
        "health_outcome_notes": "",
        "exposure_name": "folate",
        "exposure_details": "",
        "number_studies": 2,
        "metric": meta_data.metric.id,
        "statistical_notes": "",
        "n": 500,
        "estimate": 1.2,
        "heterogeneity": "",
        "lower_ci": 0.9,
        "upper_ci": 1.5,
        "ci_units": 0.95,
        "adjustment_factors": [meta_data.factor.id],
        "notes": "",
    }
    return data | kw


@pytest.mark.django_db
class TestMetaProtocolForm:
    def test_create_helper(self, meta_data):
        form = forms.MetaProtocolForm(parent=meta_data.study)
        assert form.instance.study == meta_data.study
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == forms.MetaProtocolForm.CREATE_LEGEND
        assert helper.kwargs["cancel_url"] == meta_data.study.get_absolute_url()

    def test_update_helper(self, meta_data):
        form = forms.MetaProtocolForm(instance=meta_data.protocol)
        helper = form.helper
        assert helper.kwargs["legend_text"] == "Update Protocol 1"
        assert helper.kwargs["help_text"] == forms.MetaProtocolForm.UPDATE_HELP_TEXT
        assert helper.kwargs["cancel_url"] == meta_data.protocol.get_absolute_url()

    def test_criteria_filtered_to_assessment(self, meta_data):
        form = forms.MetaProtocolForm(parent=meta_data.study)
        for field in forms.MetaProtocolForm.CRITERION_FIELDS:
            assert form.fields[field].widget.filters == {"assessment_id": meta_data.assessment.id}

    def test_valid(self, meta_data):
        form = forms.MetaProtocolForm(protocol_data(meta_data), parent=meta_data.study)
        assert form.is_valid(), form.errors
        protocol = form.save()
        assert protocol.study == meta_data.study
        assert list(protocol.inclusion_criteria.all()) == [meta_data.inclusion]
        assert list(protocol.exclusion_criteria.all()) == [meta_data.exclusion]

    def test_invalid(self, meta_data):
        form = forms.MetaProtocolForm({}, parent=meta_data.study)
        assert not form.is_valid()
        assert {"name", "total_studies_identified"} <= set(form.errors)


@pytest.mark.django_db
class TestMetaResultForm:
    def test_create_helper(self, meta_data):
        form = forms.MetaResultForm(parent=meta_data.protocol, assessment=meta_data.assessment)
        assert form.instance.protocol == meta_data.protocol
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.kwargs["legend_text"] == forms.MetaResultForm.CREATE_LEGEND
        assert helper.kwargs["cancel_url"] == meta_data.protocol.get_absolute_url()

    def test_update_helper(self, meta_data):
        form = forms.MetaResultForm(instance=meta_data.result, assessment=meta_data.assessment)
        helper = form.helper
        assert helper.kwargs["legend_text"] == "Update Result 1"
        assert helper.kwargs["help_text"] == forms.MetaResultForm.UPDATE_HELP_TEXT
        assert helper.kwargs["cancel_url"] == meta_data.result.get_absolute_url()

    def test_widget_filters(self, meta_data):
        form = forms.MetaResultForm(parent=meta_data.protocol, assessment=meta_data.assessment)
        aid = meta_data.assessment.id
        for field in ("health_outcome", "exposure_name"):
            assert form.fields[field].widget.filters["protocol__study__assessment_id"] == aid
        assert form.fields["adjustment_factors"].widget.filters == {"assessment_id": aid}

    def test_valid(self, meta_data):
        form = forms.MetaResultForm(
            result_data(meta_data), parent=meta_data.protocol, assessment=meta_data.assessment
        )
        assert form.is_valid(), form.errors
        result = form.save()
        assert result.protocol == meta_data.protocol
        assert list(result.adjustment_factors.all()) == [meta_data.factor]

    def test_invalid(self, meta_data):
        form = forms.MetaResultForm({}, parent=meta_data.protocol, assessment=meta_data.assessment)
        assert not form.is_valid()
        assert {"label", "health_outcome", "metric", "estimate", "lower_ci", "upper_ci"} <= set(
            form.errors
        )


@pytest.mark.django_db
class TestSingleResultForm:
    def test_study_queryset(self, meta_data):
        baker.make("study.Study", assessment=meta_data.assessment, epi=False)
        baker.make("study.Study", epi=True)  # other assessment
        form = forms.SingleResultForm(parent=meta_data.result, assessment=meta_data.assessment)
        assert form.instance.meta_result == meta_data.result
        assert list(form.fields["study"].queryset) == [meta_data.single_study]

    def test_valid(self, meta_data):
        data = {
            "study": meta_data.single_study.id,
            "exposure_name": "Single 3",
            "weight": 0.5,
            "n": 10,
            "estimate": 1.1,
            "lower_ci": 1.0,
            "upper_ci": 1.2,
            "ci_units": 0.95,
            "notes": "",
        }
        form = forms.SingleResultForm(
            data, parent=meta_data.result, assessment=meta_data.assessment
        )
        assert form.is_valid(), form.errors
        assert form.save().meta_result == meta_data.result

    @pytest.mark.parametrize("weight", [-0.1, 1.1])
    def test_weight_range(self, meta_data, weight):
        data = {"exposure_name": "Single 3", "weight": weight}
        form = forms.SingleResultForm(
            data, parent=meta_data.result, assessment=meta_data.assessment
        )
        assert not form.is_valid()
        assert "weight" in form.errors

    def test_study_from_other_assessment(self, meta_data):
        other = baker.make("study.Study", epi=True)
        data = {"exposure_name": "Single 3", "study": other.id}
        form = forms.SingleResultForm(
            data, parent=meta_data.result, assessment=meta_data.assessment
        )
        assert not form.is_valid()
        assert "study" in form.errors


@pytest.mark.django_db
class TestSingleResultFormset:
    def test_assessment_passed_to_forms(self, meta_data):
        formset = forms.SingleResultFormset(
            queryset=models.SingleResult.objects.none(), assessment=meta_data.assessment
        )
        form = formset.forms[0]
        assert list(form.fields["study"].queryset) == [meta_data.single_study]

    def test_existing_results(self, meta_data):
        formset = forms.SingleResultFormset(
            queryset=meta_data.result.single_results.all().order_by("pk"),
            assessment=meta_data.assessment,
        )
        assert len(formset.forms) == 3  # two existing and one extra


@pytest.mark.django_db
class TestMetaResultSelectorForm:
    def test_queryset_limited_to_protocol(self, meta_data):
        other_protocol = baker.make("epimeta.MetaProtocol", study=meta_data.study)
        baker.make("epimeta.MetaResult", protocol=other_protocol, metric=meta_data.metric)
        form = forms.MetaResultSelectorForm(parent=meta_data.protocol)
        assert list(form.fields["selector"].queryset) == [meta_data.result]

    def test_success_url(self, meta_data):
        form = forms.MetaResultSelectorForm(
            {"selector": meta_data.result.id}, parent=meta_data.protocol
        )
        assert form.is_valid(), form.errors
        assert form.get_success_url().endswith(
            f"/epi-meta/protocol/{meta_data.protocol.id}/result/create/?initial={meta_data.result.id}"
        )
