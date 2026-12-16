import json
from io import StringIO

import pandas as pd
import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.assessment.models import AssessmentValue

JSON = "?format=json"


@pytest.mark.django_db
class TestDashboardViewSet:
    @property
    def url(self):
        return reverse("api:admin_dashboard-media")

    def test_admin(self, media_root, roles, make_client):
        resp = make_client(roles.admin, api=True).get(self.url + JSON)
        assert resp.status_code == 200

    def test_staff(self, media_root, roles, make_client):
        # staff members are administrators for the api
        assert make_client(roles.staff, api=True).get(self.url + JSON).status_code == 200

    @pytest.mark.parametrize("role", [None, "user"])
    def test_denied(self, media_root, roles, role, make_client):
        client = make_client(getattr(roles, role) if role else None, api=True)
        assert client.get(self.url).status_code == 403

    def test_media_report(self, media_root, roles, make_client):
        (media_root / "example.txt").write_text("hello\n")
        client = make_client(roles.admin, api=True)

        # the report is available in many formats
        resp = client.get(self.url + "?format=csv")
        assert resp.status_code == 200
        header, row, *_ = resp.content.decode().split("\n")
        assert header == "name,extension,full_path,hash,uri,media_preview,size_mb,created,modified"
        assert row.startswith("example.txt,.txt,")
        assert "http://testserver/media/example.txt" in row

        resp = client.get(self.url + JSON)
        (row,) = resp.json()
        assert row["name"] == "example.txt"
        assert row["extension"] == ".txt"
        assert row["media_preview"].startswith("http://testserver/")

    def test_media_report_empty(self, media_root, roles, make_client):
        resp = make_client(roles.admin, api=True).get(self.url + JSON)
        assert resp.status_code == 200
        assert resp.json() == []


@pytest.mark.django_db
class TestDiagnosticViewSet:
    @property
    def url(self):
        return reverse("api:diagnostic-throttle")

    @pytest.mark.parametrize("role", [None, "user"])
    def test_denied(self, roles, role, make_client):
        client = make_client(getattr(roles, role) if role else None, api=True)
        assert client.get(self.url).status_code == 403

    def test_identity(self, roles, make_client):
        resp = make_client(roles.admin, api=True).get(self.url)
        assert resp.status_code == 200
        # the identity of a request is the client's address
        assert resp.json() == {"identity": "127.0.0.1"}

    def test_throttled(self, roles, make_client):
        client = make_client(roles.admin, api=True)
        for _ in range(5):
            assert client.get(self.url).status_code == 200
        # more than 5 per minute
        assert client.get(self.url).status_code == 429

    def test_throttle_is_per_user(self, roles, make_client):
        admin_client = make_client(roles.admin, api=True)
        staff_client = make_client(roles.staff, api=True)
        for _ in range(5):
            admin_client.get(self.url)
        assert admin_client.get(self.url).status_code == 429
        assert staff_client.get(self.url).status_code == 200


@pytest.mark.django_db
class TestReportsViewSet:
    @property
    def url(self):
        return reverse("api:admin_reports-values")

    @pytest.fixture
    def values(self, db):
        first = baker.make("assessment.Assessment", name="Alpha assessment", year=2020)
        second = baker.make("assessment.Assessment", name="Beta assessment", year=2021)
        return (
            baker.make("assessment.AssessmentValue", assessment=first, system="Hepatic"),
            baker.make("assessment.AssessmentValue", assessment=second, system="Renal"),
        )

    @pytest.mark.parametrize("role", [None, "user"])
    def test_denied(self, values, roles, role, make_client):
        client = make_client(getattr(roles, role) if role else None, api=True)
        assert client.get(self.url).status_code == 403

    def test_values(self, values, roles, make_client):
        resp = make_client(roles.admin, api=True).get(self.url + JSON)
        assert resp.status_code == 200
        df = pd.read_json(StringIO(resp.content.decode()))
        assert len(df) == AssessmentValue.objects.count()
        assert {"Hepatic", "Renal"} <= set(df["assessment_value-system"])
        assert "assessment-name" in df.columns

    def test_filter(self, values, roles, make_client):
        client = make_client(roles.admin, api=True)
        resp = client.get(self.url + JSON + "&name=alpha")
        data = json.loads(resp.content)
        assert [row["assessment_value-system"] for row in data] == ["Hepatic"]

        resp = client.get(self.url + JSON + "&year=2021")
        data = json.loads(resp.content)
        assert [row["assessment_value-system"] for row in data] == ["Renal"]

    def test_ordering(self, values, roles, make_client):
        client = make_client(roles.admin, api=True)
        resp = client.get(self.url + JSON + "&name=assessment&order_by=-name")
        data = json.loads(resp.content)
        assert [row["assessment_value-system"] for row in data] == ["Renal", "Hepatic"]

    def test_csv(self, values, roles, make_client):
        resp = make_client(roles.admin, api=True).get(self.url + "?format=csv")
        assert resp.status_code == 200
        header = resp.content.decode().split("\n")[0]
        assert "assessment-name" in header
        assert "assessment_value-system" in header
