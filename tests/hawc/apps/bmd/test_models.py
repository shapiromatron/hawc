import pybmds
import pytest

from hawc.apps.bmd import constants, models


@pytest.mark.django_db
class TestSession:
    def test_create_new(self, bmd_data, bmd_sessions):
        for session, dtype in [(bmd_sessions.dichotomous, "D"), (bmd_sessions.continuous, "C")]:
            assert session.version == pybmds.__version__
            assert session.active is False
            assert session.date_executed is None
            assert session.get_settings().dtype == dtype
            assert session.dose_units_id == bmd_data.dose_units.id
            assert session.selected["model_index"] == -1

    def test_urls_and_relations(self, bmd_data, bmd_sessions):
        session = bmd_sessions.dichotomous
        for url in [
            session.get_absolute_url(),
            session.get_update_url(),
            session.get_delete_url(),
            session.get_api_url(),
            session.get_report_url(),
            session.get_execute_status_url(),
        ]:
            assert str(session.id) in url
        assert str(session) == "BMD session"
        assert session.get_assessment() == bmd_data.assessment
        assert session.get_study() == bmd_data.study

    def test_is_bmds_version2(self, bmd_sessions):
        assert bmd_sessions.legacy.is_bmds_version2() is True
        assert bmd_sessions.dichotomous.is_bmds_version2() is False

    def test_is_finished_and_has_results(self, bmd_sessions):
        session = bmd_sessions.dichotomous
        assert session.is_finished is False
        assert session.has_results is False
        session.errors = {"traceback": "oops"}
        assert session.is_finished is True
        assert session.has_results is False
        session.errors = {}
        session.outputs = {"a": 1}
        assert session.is_finished is True

    @pytest.mark.parametrize(("endpoint", "n_models"), [("dichotomous", 11), ("continuous", 7)])
    def test_execute_and_select(self, bmd_sessions, endpoint, n_models):
        session = getattr(bmd_sessions, endpoint)
        session.execute()
        session.refresh_from_db()
        assert session.date_executed is not None
        assert session.has_results is True
        assert len(session.outputs["models"]) == n_models

        selected = constants.SelectedModel(model_index=1, notes="notes!")
        session.set_selected_model(selected)
        assert session.active is True
        assert session.selected["model_index"] == 1
        assert session.outputs["selected"] == {"model_index": 1, "notes": "notes!"}

    def test_reset_execution(self, bmd_executed):
        bmd_executed.set_selected_model(constants.SelectedModel(model_index=0))
        bmd_executed.errors = {"a": 1}
        bmd_executed.reset_execution()
        assert bmd_executed.outputs == {}
        assert bmd_executed.errors == {}
        assert bmd_executed.active is False
        assert bmd_executed.date_executed is None
        assert bmd_executed.selected["model_index"] == -1

    def test_deactivate_similar_sessions(self, bmd_data, bmd_sessions):
        a = bmd_sessions.dichotomous
        b = models.Session.create_new(bmd_data.dichotomous)
        models.Session.objects.filter(id__in=[a.id, b.id]).update(active=True)
        a.deactivate_similar_sessions()
        a.refresh_from_db()
        b.refresh_from_db()
        assert a.active is True
        assert b.active is False

    def test_get_endpoint_serialized(self, bmd_data, bmd_sessions):
        data = bmd_sessions.dichotomous.get_endpoint_serialized()
        assert data["id"] == bmd_data.dichotomous.id

    def test_get_input_options(self, bmd_sessions):
        assert bmd_sessions.dichotomous.get_input_options()["dtype"] == "D"
        assert bmd_sessions.continuous.get_input_options()["dtype"] == "C"

    def test_get_session(self, bmd_executed, bmd_sessions):
        assert isinstance(bmd_executed.get_session(), pybmds.Session)
        with pytest.raises(ValueError, match="Cannot build session"):
            bmd_sessions.legacy.get_session()

    @pytest.mark.parametrize(
        ("selected", "expect_model"),
        [
            (constants.SelectedModel(), False),
            (constants.SelectedModel(model_index=0), True),
        ],
    )
    def test_get_selected_model_v2(self, bmd_executed, selected, expect_model):
        bmd_executed.set_selected_model(selected)
        bmd_executed.save()
        data = models.Session.get_selected_model(bmd_executed)
        assert data["endpoint_id"] == bmd_executed.endpoint_id
        assert data["dose_units_id"] == bmd_executed.dose_units_id
        assert data["session_url"] == bmd_executed.get_absolute_url()
        if expect_model:
            assert data["model"]["dose_units"] == bmd_executed.dose_units_id
        else:
            assert data["model"] is None

    def test_get_selected_model_v1(self, bmd_sessions):
        legacy = bmd_sessions.legacy
        legacy.outputs = {"models": [{"id": 5, "name": "Logistic"}]}
        legacy.selected = {"version": 1, "model_id": 5}
        data = models.Session.get_selected_model(legacy)
        assert data["model"]["name"] == "Logistic"
        assert data["model"]["dose_units"] == legacy.dose_units_id
        # no model chosen
        legacy.selected = {"version": 1, "model_id": None}
        assert models.Session.get_selected_model(legacy)["model"] is None

    def test_signals_invalidate_endpoint_cache(self, bmd_executed):
        endpoint = bmd_executed.endpoint
        session_id = bmd_executed.id
        # the legacy fixture session is also cached; look only at the current-version one
        bmds = lambda: [  # noqa: E731
            b for b in endpoint.get_json(json_encode=False)["bmds"] if b["version"] == 2
        ]

        # prime the cache; only active sessions are listed, and this one isn't active yet
        assert bmds() == []

        # selecting a model and saving clears the cache
        bmd_executed.set_selected_model(constants.SelectedModel(model_index=0))
        bmd_executed.save()
        data = bmds()
        assert len(data) == 1
        assert data[0]["model"] is not None

        # deleting clears it again
        bmd_executed.delete()
        assert not models.Session.objects.filter(id=session_id).exists()
        assert bmds() == []
