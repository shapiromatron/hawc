from io import BytesIO

import pytest
from docx import Document

from hawc.apps.bmd import constants


@pytest.mark.django_db
class TestSessionViewSet:
    def test_retrieve_bmds2(self, bmd_sessions, bmd_roles, make_client):
        client = make_client(bmd_roles.team, api=True)
        resp = client.get(bmd_sessions.legacy.get_api_url())
        assert resp.status_code == 200
        data = resp.json()
        assert data["inputs"]["version"] == 1
        assert data["selected"]["version"] == 1
        assert "model_options" in data

    def test_retrieve_bmds3(self, bmd_sessions, bmd_roles, make_client):
        client = make_client(bmd_roles.team, api=True)
        resp = client.get(bmd_sessions.dichotomous.get_api_url())
        assert resp.status_code == 200
        data = resp.json()
        assert data["inputs"]["version"] == 2
        assert data["input_options"]["dtype"] == "D"

    def test_execute_status(self, bmd_sessions, bmd_executed, bmd_data, bmd_roles, make_client):
        client = make_client(bmd_roles.team, api=True)
        # executed; returns the full serializer
        resp = client.get(bmd_executed.get_execute_status_url())
        assert resp.status_code == 200
        assert resp.json()["is_finished"] is True
        assert "outputs" in resp.json()
        # not executed; returns the status serializer
        resp = client.get(bmd_sessions.continuous.get_execute_status_url())
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_finished"] is False
        assert data["date_executed"] is None
        assert "outputs" not in data

    def test_legacy_restrictions(self, bmd_sessions, bmd_roles, make_client):
        client = make_client(bmd_roles.team, api=True)
        legacy = bmd_sessions.legacy
        for resp in [
            client.patch(legacy.get_api_url(), data={}, format="json"),
            client.get(legacy.get_execute_status_url()),
            client.get(legacy.get_report_url()),
        ]:
            assert resp.status_code == 400
            assert b"legacy" in resp.content.lower()

    def test_update_permissions(self, bmd_sessions, bmd_roles, make_client):
        url = bmd_sessions.dichotomous.get_api_url()
        for user in (None, bmd_roles.other, bmd_roles.reviewer):
            client = make_client(user, api=True)
            assert client.patch(url, data={}, format="json").status_code in (401, 403)

    @pytest.mark.parametrize("payload", [{}, {"action": "not-real"}])
    def test_update_noop_actions(self, bmd_sessions, bmd_roles, make_client, payload):
        session = bmd_sessions.dichotomous
        client = make_client(bmd_roles.team, api=True)
        resp = client.patch(session.get_api_url(), data=payload, format="json")
        assert resp.status_code == 200
        assert resp.json() == {"status": "success", "id": session.id}

    def test_update_invalid(self, bmd_sessions, bmd_roles, make_client):
        client = make_client(bmd_roles.team, api=True)
        resp = client.patch(
            bmd_sessions.dichotomous.get_api_url(),
            data={"action": "select", "selected": {"model_index": "A"}},
            format="json",
        )
        assert resp.status_code == 400

    def test_update_select(self, bmd_executed, bmd_roles, make_client):
        client = make_client(bmd_roles.team, api=True)
        selected = constants.SelectedModel(model_index=1, notes="Hi").model_dump(by_alias=True)
        resp = client.patch(
            bmd_executed.get_api_url(),
            data={"action": "select", "selected": selected},
            format="json",
        )
        assert resp.status_code == 200
        bmd_executed.refresh_from_db()
        assert bmd_executed.selected == selected
        assert bmd_executed.active is True

    def test_update_execute(self, bmd_sessions, default_inputs, bmd_roles, make_client):
        session = bmd_sessions.continuous
        default_inputs["settings"]["bmr_value"] = 0.2
        client = make_client(bmd_roles.team, api=True)
        resp = client.patch(
            session.get_api_url(),
            data={"action": "execute", "inputs": default_inputs},
            format="json",
        )
        assert resp.status_code == 200
        session.refresh_from_db()
        assert session.inputs["settings"]["bmr_value"] == 0.2
        assert session.has_results is True

    def test_report(self, bmd_executed, bmd_sessions, bmd_roles, make_client):
        client = make_client(bmd_roles.team, api=True)
        resp = client.get(bmd_executed.get_report_url())
        assert resp.status_code == 200
        assert len(Document(BytesIO(resp.content)).paragraphs) > 0

        # not yet executed
        resp = client.get(bmd_sessions.continuous.get_report_url())
        assert resp.status_code == 400
        assert b"executed" in resp.content

    def test_view_permissions(self, bmd_executed, bmd_roles, make_client):
        url = bmd_executed.get_api_url()
        for user in (bmd_roles.reviewer, bmd_roles.team, bmd_roles.pm, bmd_roles.admin):
            assert make_client(user, api=True).get(url).status_code == 200
        for user in (None, bmd_roles.other):
            assert make_client(user, api=True).get(url).status_code in (401, 403)
