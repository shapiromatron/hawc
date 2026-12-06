import pytest
from model_bakery import baker

from hawc.apps.summary.actions.rob import get_rob_visual_form_data
from hawc.apps.summary.constants import StudyType


@pytest.mark.django_db
class TestGetRobVisualFormData:
    def test_bioassay(self, summary_data):
        data = get_rob_visual_form_data(summary_data.assessment.id, StudyType.BIOASSAY)
        metrics = list(data["metrics"])
        assert metrics == [
            {
                "id": summary_data.metric.id,
                "name": "Metric 1",
                "sort_order": summary_data.metric.sort_order,
                "domain__id": summary_data.domain.id,
                "domain__name": "Domain 1",
                "domain__sort_order": summary_data.domain.sort_order,
            }
        ]
        scores = list(data["scores"])
        assert len(scores) == 1
        score = scores[0]
        assert score["id"] == summary_data.score.id
        assert score["score"] == 17
        assert score["score_label"] == "Definitely low risk of bias"
        assert score["riskofbias__study__id"] == summary_data.study.id
        assert score["riskofbias__study__short_citation"] == "Foo et al. 2020"
        assert score["metric_id"] == summary_data.metric.id

    @pytest.mark.parametrize("study_type", [StudyType.EPI, StudyType.IN_VITRO])
    def test_no_studies_of_type(self, summary_data, study_type):
        data = get_rob_visual_form_data(summary_data.assessment.id, study_type)
        assert len(data["metrics"]) == 1  # the metric is required for all study types
        assert list(data["scores"]) == []

    def test_metric_not_required(self, summary_data):
        summary_data.metric.required_animal = False
        summary_data.metric.save()
        data = get_rob_visual_form_data(summary_data.assessment.id, StudyType.BIOASSAY)
        assert list(data["metrics"]) == []

    def test_other_assessment(self, summary_data):
        other = baker.make("assessment.Assessment")
        data = get_rob_visual_form_data(other.id, StudyType.BIOASSAY)
        assert list(data["metrics"]) == []
        assert list(data["scores"]) == []

    def test_non_final_scores_excluded(self, summary_data):
        summary_data.riskofbias.final = False
        summary_data.riskofbias.save()
        data = get_rob_visual_form_data(summary_data.assessment.id, StudyType.BIOASSAY)
        assert list(data["scores"]) == []

    def test_unsupported_study_type(self, summary_data):
        with pytest.raises(KeyError):
            get_rob_visual_form_data(summary_data.assessment.id, StudyType.ECO)
