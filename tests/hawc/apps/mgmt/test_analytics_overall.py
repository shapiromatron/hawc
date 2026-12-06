import pytest
from model_bakery import baker

from hawc.apps.animal.models import Endpoint, EndpointGroup
from hawc.apps.assessment.models import Assessment
from hawc.apps.lit.models import Reference, ReferenceTags
from hawc.apps.mgmt.analytics import overall
from hawc.apps.myuser.models import HAWCUser
from hawc.apps.study.models import Study
from hawc.apps.summary.models import Visual

from ..bmd.data import build_bmd_data

PERCENT_KEYS = {
    "references_tagged_percent",
    "assessments_with_studies_percent",
    "studies_with_rob_percent",
    "endpoints_with_data_percent",
    "results_with_data_percent",
    "iv_endpoints_with_data_percent",
    "assessments_with_visuals_percent",
}


@pytest.mark.django_db
class TestComputeObjectCounts:
    def test_keys(self, mgmt_data):
        counts = overall.compute_object_counts()
        assert PERCENT_KEYS <= set(counts)
        assert {"updated", "users", "assessments", "references", "studies", "endpoints"} <= set(
            counts
        )

    def test_counts_match_database(self, mgmt_data):
        counts = overall.compute_object_counts()
        assert counts["users"] == HAWCUser.objects.count()
        assert counts["assessments"] == Assessment.objects.count()
        assert counts["studies"] == Study.objects.count()
        assert counts["references"] == Reference.objects.count()
        assert counts["tags"] == ReferenceTags.objects.count()
        assert counts["endpoints"] == Endpoint.objects.count()
        assert counts["visuals"] == Visual.objects.count()
        assert counts["assessments_with_studies"] == len(
            set(Study.objects.values_list("assessment_id", flat=True))
        )

    def test_percentages_are_fractions(self, mgmt_data):
        counts = overall.compute_object_counts()
        for key in PERCENT_KEYS:
            assert 0 <= counts[key] <= 1

    def test_new_objects_are_counted(self, mgmt_data):
        before = overall.compute_object_counts()
        data = build_bmd_data(mgmt_data.assessment)
        baker.make("lit.Reference", assessment=mgmt_data.assessment)
        baker.make("summary.Visual", assessment=mgmt_data.assessment, visual_type=0)
        after = overall.compute_object_counts()
        assert after["endpoints"] == before["endpoints"] + 5
        assert after["endpoints_with_data"] == before["endpoints_with_data"] + 5
        # the new study has a reference
        assert after["references"] == before["references"] + 2
        assert after["visuals"] == before["visuals"] + 1
        assert after["studies"] == before["studies"] + 1
        assert EndpointGroup.objects.filter(endpoint=data.continuous).count() == 5

    def test_empty_database(self, db):
        # the fixture database isn't empty; remove content which is counted
        Assessment.objects.all().delete()
        counts = overall.compute_object_counts()
        assert counts["assessments"] == 0
        assert counts["studies"] == 0
        for key in PERCENT_KEYS:
            assert counts[key] == 0
