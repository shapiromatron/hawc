import pytest
from django.urls import reverse
from model_bakery import baker
from pybmds import __version__ as pybmds_version

from hawc.apps.animal.models import Endpoint
from hawc.apps.bmd import constants
from hawc.apps.bmd.models import Session


@pytest.mark.django_db
class TestSession:
    @pytest.mark.parametrize(
        ("attr", "dtype", "settings_cls"),
        [
            ("continuous", "C", constants.ContinuousInputSettings),
            ("dichotomous", "D", constants.DichotomousInputSettings),
            ("dichotomous_cancer", "D", constants.DichotomousInputSettings),
        ],
    )
    def test_create_new_by_data_type(self, bmd_data, attr, dtype, settings_cls):
        endpoint = getattr(bmd_data, attr)
        session = Session.create_new(endpoint)
        session.refresh_from_db()
        assert session.endpoint == endpoint
        assert session.version == pybmds_version
        assert session.dose_units_id == bmd_data.dose_units.id
        assert session.active is False
        assert session.date_executed is None
        assert session.outputs == {}
        assert session.errors == {}
        assert session.selected == constants.SelectedModel().model_dump(by_alias=True)
        settings = session.get_settings()
        assert settings.version == 2
        assert settings.dtype == dtype
        assert isinstance(settings.settings, settings_cls)

    def test_unsupported_data_type(self, bmd_data):
        with pytest.raises(ValueError, match="Cannot create default"):
            Session.create_new(bmd_data.not_reported)

    def test_str_and_meta(self, session):
        assert str(session) == "BMD session"
        assert Session._meta.verbose_name_plural == "BMD sessions"

    def test_relations(self, bmd_data, session):
        assert session.get_assessment() == bmd_data.assessment
        assert session.get_study() == bmd_data.study
        assert session.BREADCRUMB_PARENT == "endpoint"

    def test_urls(self, session):
        pk = session.id
        assert session.get_absolute_url() == reverse("bmd:session_detail", args=(pk,))
        assert session.get_update_url() == reverse("bmd:session_update", args=(pk,))
        assert session.get_delete_url() == reverse("bmd:session_delete", args=(pk,))
        assert session.get_api_url() == reverse("bmd:api:session-detail", args=(pk,))
        assert session.get_report_url() == reverse("bmd:api:session-report", args=(pk,))
        assert session.get_execute_status_url() == reverse(
            "bmd:api:session-execute-status", args=(pk,)
        )

    def test_latest(self, bmd_data, session):
        newer = Session.create_new(bmd_data.dichotomous)
        assert Session.objects.latest() == newer
        assert Session.objects.filter(endpoint=bmd_data.continuous).latest() == session

    @pytest.mark.parametrize(
        ("version", "expected"),
        [("BMDS2601", True), ("BMDS270", True), ("24.1", False), ("25.1", False), ("", False)],
    )
    def test_is_bmds_version2(self, version, expected):
        assert Session(version=version).is_bmds_version2() is expected

    def test_get_endpoint_serialized(self, bmd_data, session):
        data = session.get_endpoint_serialized()
        assert data["id"] == bmd_data.continuous.id
        assert data["name"] == "Continuous"

    @pytest.mark.parametrize(
        ("attr", "dtype"), [("continuous", "C"), ("dichotomous", "D"), ("dichotomous_cancer", "DC")]
    )
    def test_get_input_options(self, bmd_data, attr, dtype):
        session = Session.create_new(getattr(bmd_data, attr))
        assert session.get_input_options() == constants.get_input_options(dtype)

    @pytest.mark.parametrize(
        ("kwargs", "is_finished", "has_results"),
        [
            ({}, False, False),
            ({"date_executed": "now"}, True, False),
            ({"outputs": {"a": 1}}, True, False),
            ({"errors": {"traceback": "x"}}, True, False),
            ({"date_executed": "now", "outputs": {"a": 1}}, True, True),
            ({"date_executed": "now", "errors": {"traceback": "x"}}, True, False),
        ],
    )
    def test_is_finished_and_has_results(self, kwargs, is_finished, has_results):
        from django.utils import timezone

        kwargs = {k: timezone.now() if v == "now" else v for k, v in kwargs.items()}
        session = Session(**kwargs)
        assert session.is_finished is is_finished
        assert session.has_results is has_results

    @pytest.mark.parametrize(("attr", "n_models"), [("continuous", 7), ("dichotomous", 11)])
    def test_execute_by_data_type(self, bmd_data, attr, n_models):
        session = Session.create_new(getattr(bmd_data, attr))
        assert session.date_executed is None
        session.execute()
        session.refresh_from_db()
        assert session.date_executed is not None
        assert len(session.outputs["models"]) == n_models
        assert session.errors == {}
        assert session.is_finished is True
        assert session.has_results is True

    def test_reset_execution(self, executed):
        selected = constants.SelectedModel(model_index=1, notes="notes")
        executed.set_selected_model(selected)
        assert executed.active is True
        executed.reset_execution()
        assert executed.outputs == {}
        assert executed.errors == {}
        assert executed.selected == constants.SelectedModel().model_dump(by_alias=True)
        assert executed.active is False
        assert executed.date_executed is None
        assert executed.is_finished is False

    def test_set_selected_model(self, executed):
        assert executed.active is False
        selected = constants.SelectedModel(model_index=1, notes="notes!")
        executed.set_selected_model(selected)
        assert executed.active is True
        assert executed.selected["model_index"] == 1
        assert executed.outputs["selected"] == {"model_index": 1, "notes": "notes!"}

    def test_set_selected_model_none(self, executed):
        executed.set_selected_model(constants.SelectedModel(notes="no model"))
        assert executed.outputs["selected"] == {"model_index": None, "notes": "no model"}

    def test_get_selected_model_version2(self, bmd_data, executed):
        executed.set_selected_model(constants.SelectedModel(model_index=2, model="Hill"))
        selected = executed.get_selected_model()
        assert selected["model"] == executed.outputs["models"][2]
        assert selected["model"]["dose_units"] == bmd_data.dose_units.id
        assert selected["endpoint_id"] == bmd_data.continuous.id
        assert selected["dose_units_id"] == bmd_data.dose_units.id
        assert selected["session_url"] == executed.get_absolute_url()
        assert selected["version"] == 2

    def test_get_selected_model_none_selected(self, bmd_data, executed):
        selected = executed.get_selected_model()
        assert selected["model"] is None
        assert selected["endpoint_id"] == bmd_data.continuous.id

    def test_get_selected_model_version1(self, bmd_data, legacy_session):
        legacy_session.outputs = {"models": [{"id": 5, "name": "a"}, {"id": 6, "name": "b"}]}
        legacy_session.selected = {"version": 1, "model_id": 6}
        selected = legacy_session.get_selected_model()
        assert selected["model"] == {"id": 6, "name": "b", "dose_units": bmd_data.dose_units.id}

        # model not selected
        legacy_session.selected = {"version": 1, "model_id": None}
        assert legacy_session.get_selected_model()["model"] is None

    def test_get_selected_model_unknown_version(self, session):
        session.selected = {"version": 3}
        assert session.get_selected_model()["model"] is None

    def test_deactivate_similar_sessions(self, bmd_data, executed):
        other = Session.create_new(bmd_data.continuous)
        different_units = baker.make(
            "bmd.Session",
            endpoint=bmd_data.continuous,
            dose_units=bmd_data.other_units,
            version="25.1",
            active=True,
        )
        different_endpoint = Session.create_new(bmd_data.dichotomous)
        Session.objects.update(active=True)

        executed.deactivate_similar_sessions()
        active = set(Session.objects.filter(active=True).values_list("id", flat=True))
        assert executed.id in active
        assert other.id not in active
        assert {different_units.id, different_endpoint.id} <= active

    def test_get_session(self, executed):
        session = executed.get_session()
        assert len(session.models) == 7

    def test_get_session_legacy(self, legacy_session):
        with pytest.raises(ValueError, match="Cannot build session"):
            legacy_session.get_session()

    def test_create_report(self, rf, executed):
        request = rf.get("/")
        export = executed.create_report(request)
        assert export.filename == "continuous"
        text = "\n".join(p.text for p in export.docx.paragraphs)
        assert "Continuous" in text
        # the analysis url is absolute
        assert "Analysis URL:" in text

    def test_endpoint_bmd_sessions_relation(self, bmd_data, session):
        endpoint = Endpoint.objects.get(id=bmd_data.continuous.id)
        assert endpoint.get_latest_bmd_session() == session
        assert Endpoint.objects.get(id=bmd_data.dichotomous.id).get_latest_bmd_session() is None
