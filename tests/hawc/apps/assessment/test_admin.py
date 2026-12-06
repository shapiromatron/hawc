import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.vocab.constants import VocabularyNamespace

from ..test_utils import get_client


@pytest.mark.django_db
class TestDSSXToxAdmin:
    def test_list(self):
        client = get_client("admin")
        url = reverse("admin:assessment_dsstox_changelist")
        resp = client.get(url)
        assert resp.status_code == 200


@pytest.mark.django_db
class TestMigrateTermsAction:
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    def post(self, ids):
        client = get_client("admin")
        url = reverse("admin:assessment_assessment_changelist")
        return client.post(url, {"action": "migrate_terms", "_selected_action": ids})

    def test_success(self):
        assessment = baker.make("assessment.Assessment", vocabulary=VocabularyNamespace.EHV)
        resp = self.post([assessment.id])
        assert resp.headers["Content-Type"] == self.XLSX
        assert resp.headers["Content-Disposition"] == (
            f"attachment; filename=assessment-{assessment.id}-term-migration.xlsx"
        )

    def test_one_item_only(self):
        items = baker.make("assessment.Assessment", vocabulary=VocabularyNamespace.EHV, _quantity=2)
        resp = self.post([item.id for item in items])
        assert resp.status_code == 302
        assert resp.headers.get("Content-Type") != self.XLSX

    def test_requires_vocabulary(self):
        assessment = baker.make("assessment.Assessment", vocabulary=None)
        resp = self.post([assessment.id])
        assert resp.status_code == 302
        assert resp.headers.get("Content-Type") != self.XLSX
