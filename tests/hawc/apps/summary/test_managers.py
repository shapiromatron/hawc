import pytest
from model_bakery import baker

from hawc.apps.summary import models


@pytest.fixture
def other(summary_data):
    """Tables and visuals in a second assessment, which is not public."""
    assessment = baker.make("assessment.Assessment", name="Zzz other")
    table = baker.make(
        "summary.SummaryTable", assessment=assessment, title="Other table", slug="other"
    )
    visual = baker.make(
        "summary.Visual", assessment=assessment, title="Other visual", slug="other", settings={}
    )
    return assessment, table, visual


@pytest.mark.django_db
class TestSummaryTableManager:
    def test_clonable_queryset(self, summary_data, summary_roles, other):
        assessment, table, _ = other
        clonable = models.SummaryTable.objects.clonable_queryset

        # only tables in assessments the user is a member of
        assert list(clonable(summary_roles.other)) == []
        assert list(clonable(summary_roles.team)) == [summary_data.table]

        # ordered by assessment name, and then by title
        assessment.reviewers.add(summary_roles.team)
        extra = baker.make(
            "summary.SummaryTable", assessment=assessment, title="Another table", slug="another"
        )
        assert list(clonable(summary_roles.team)) == [summary_data.table, extra, table]


@pytest.mark.django_db
class TestVisualManager:
    def test_clonable_queryset(self, summary_data, summary_roles, make_visual, other):
        assessment, _, visual = other
        mine = make_visual(1)
        clonable = models.Visual.objects.clonable_queryset

        assert list(clonable(summary_roles.other)) == []
        assert list(clonable(summary_roles.team)) == [mine]

        assessment.reviewers.add(summary_roles.team)
        assert list(clonable(summary_roles.team)) == [mine, visual]
