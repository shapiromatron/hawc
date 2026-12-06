from io import BytesIO

import pytest
from docx import Document

from hawc.apps.bmd import constants
from hawc.apps.bmd.models import Session


def inputs_payload(bmd_data, **settings) -> dict:
    inputs = constants.BmdInputSettings.create_default(bmd_data.continuous).model_dump()
    inputs["settings"].update(settings)
    return inputs


@pytest.mark.django_db
class TestRetrieve:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, executed, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role), api=True)
        resp = client.get(executed.get_api_url())
        assert resp.status_code == 200

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, executed, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role) if role else None, api=True)
        assert client.get(executed.get_api_url()).status_code == 403

    def test_bmds3_content(self, bmd_data, executed, bmd_roles, make_client):
        data = make_client(bmd_roles.team, api=True).get(executed.get_api_url()).json()
        assert data["id"] == executed.id
        assert data["inputs"]["version"] == 2
        assert data["selected"]["version"] == 2
        assert data["endpoint"]["id"] == bmd_data.continuous.id
        assert data["url_execute_status"] == executed.get_execute_status_url()
        assert len(data["outputs"]["models"]) == 7

    def test_bmds2_content(self, bmd_data, legacy_session, bmd_roles, make_client):
        data = make_client(bmd_roles.team, api=True).get(legacy_session.get_api_url()).json()
        assert data["version"] == "BMDS270"
        assert data["inputs"]["version"] == 1
        assert data["selected"]["version"] == 1
        assert {"logic", "model_options", "bmr_options"} <= set(data)

    def test_not_found(self, bmd_roles, make_client):
        resp = make_client(bmd_roles.admin, api=True).get("/bmd/api/session/999999/")
        assert resp.status_code == 404

    def test_list_not_available(self, bmd_roles, make_client):
        assert make_client(bmd_roles.admin, api=True).get("/bmd/api/session/").status_code == 404


@pytest.mark.django_db
class TestUpdate:
    @pytest.mark.parametrize("role", ["admin", "pm", "team"])
    def test_noop(self, session, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role), api=True)
        for data in [{}, {"action": "not-real"}]:
            resp = client.patch(session.get_api_url(), data=data, format="json")
            assert resp.status_code == 200
            assert resp.json() == {"status": "success", "id": session.id}

    @pytest.mark.parametrize("role", [None, "other", "reviewer"])
    def test_denied(self, session, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role) if role else None, api=True)
        assert client.patch(session.get_api_url(), data={}, format="json").status_code == 403

    def test_put_not_allowed(self, session, bmd_roles, make_client):
        resp = make_client(bmd_roles.pm, api=True).put(
            session.get_api_url(), data={}, format="json"
        )
        assert resp.status_code == 405

    def test_legacy_cannot_be_modified(self, legacy_session, bmd_roles, make_client):
        resp = make_client(bmd_roles.team, api=True).patch(
            legacy_session.get_api_url(), data={}, format="json"
        )
        assert resp.status_code == 400
        assert "legacy" in str(resp.json())

    def test_execute(self, bmd_data, executed, bmd_roles, make_client, celery_eager):
        url = executed.get_api_url()
        data = {"action": "execute", "inputs": inputs_payload(bmd_data, bmr_value=2)}
        resp = make_client(bmd_roles.team, api=True).patch(url, data=data, format="json")
        assert resp.status_code == 200
        assert resp.json() == {"status": "success", "id": executed.id}
        executed.refresh_from_db()
        assert executed.get_settings().settings.bmr_value == 2
        assert {m["settings"]["bmr"] for m in executed.outputs["models"]} == {2}

    def test_execute_invalid_inputs(self, bmd_data, executed, bmd_roles, make_client):
        data = {"action": "execute", "inputs": inputs_payload(bmd_data, bmr_value=-1)}
        resp = make_client(bmd_roles.team, api=True).patch(
            executed.get_api_url(), data=data, format="json"
        )
        assert resp.status_code == 400
        assert "inputs" in resp.json()
        executed.refresh_from_db()
        assert executed.has_results

    def test_select(self, bmd_data, executed, bmd_roles, make_client):
        selected = constants.SelectedModel(
            model_index=1, model="Hill", bmr="1SD", notes="Hi", bmd=1
        ).model_dump(by_alias=True)
        data = {"action": "select", "selected": selected}
        resp = make_client(bmd_roles.team, api=True).patch(
            executed.get_api_url(), data=data, format="json"
        )
        assert resp.status_code == 200
        executed.refresh_from_db()
        assert executed.selected == selected
        assert executed.active is True
        assert executed.outputs["selected"] == {"model_index": 1, "notes": "Hi"}

    def test_select_invalid(self, executed, bmd_roles, make_client):
        data = {"action": "select", "selected": {"version": 1}}
        resp = make_client(bmd_roles.team, api=True).patch(
            executed.get_api_url(), data=data, format="json"
        )
        assert resp.status_code == 400
        assert "selected" in resp.json()
        executed.refresh_from_db()
        assert executed.active is False

    def test_select_deactivates_similar(self, bmd_data, executed, bmd_roles, make_client):
        other = Session.create_new(bmd_data.continuous)
        other.active = True
        other.save()
        selected = constants.SelectedModel(model_index=1).model_dump(by_alias=True)
        resp = make_client(bmd_roles.team, api=True).patch(
            executed.get_api_url(), data={"action": "select", "selected": selected}, format="json"
        )
        assert resp.status_code == 200
        other.refresh_from_db()
        assert other.active is False


@pytest.mark.django_db
class TestExecuteStatus:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, session, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role), api=True)
        assert client.get(session.get_execute_status_url()).status_code == 200

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, session, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role) if role else None, api=True)
        assert client.get(session.get_execute_status_url()).status_code == 403

    def test_not_finished(self, session, bmd_roles, make_client):
        resp = make_client(bmd_roles.team, api=True).get(session.get_execute_status_url())
        data = resp.json()
        assert data["is_finished"] is False
        assert data["date_executed"] is None
        assert set(data) == {"id", "is_finished", "date_executed", "created", "last_updated"}

    def test_finished(self, executed, bmd_roles, make_client):
        resp = make_client(bmd_roles.team, api=True).get(executed.get_execute_status_url())
        data = resp.json()
        assert data["is_finished"] is True
        assert data["date_executed"] is not None
        # a finished session returns the complete session
        assert len(data["outputs"]["models"]) == 7

    def test_legacy(self, legacy_session, bmd_roles, make_client):
        resp = make_client(bmd_roles.team, api=True).get(legacy_session.get_execute_status_url())
        assert resp.status_code == 400


@pytest.mark.django_db
class TestReport:
    @pytest.mark.parametrize("role", ["admin", "pm", "team", "reviewer"])
    def test_success(self, executed, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role), api=True)
        resp = client.get(executed.get_report_url())
        assert resp.status_code == 200
        docx = Document(BytesIO(resp.content))
        assert len(docx.paragraphs) > 0
        text = "\n".join(p.text for p in docx.paragraphs)
        assert "Continuous" in text
        assert "http://testserver" + executed.get_absolute_url() in "".join(
            part.target_ref for part in docx.part.rels.values() if part.is_external
        )

    @pytest.mark.parametrize("role", [None, "other"])
    def test_denied(self, executed, bmd_roles, role, make_client):
        client = make_client(getattr(bmd_roles, role) if role else None, api=True)
        assert client.get(executed.get_report_url()).status_code == 403

    def test_not_executed(self, session, bmd_roles, make_client):
        resp = make_client(bmd_roles.team, api=True).get(session.get_report_url())
        assert resp.status_code == 400
        assert "Must be executed" in str(resp.content)

    def test_legacy(self, legacy_session, bmd_roles, make_client):
        resp = make_client(bmd_roles.team, api=True).get(legacy_session.get_report_url())
        assert resp.status_code == 400
