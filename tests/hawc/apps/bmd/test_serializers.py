import pytest
from model_bakery import baker
from rest_framework.exceptions import ValidationError as DrfValidationError

from hawc.apps.bmd import constants, serializers
from hawc.apps.bmd.models import Session


def inputs_payload(bmd_data, **settings) -> dict:
    inputs = constants.BmdInputSettings.create_default(bmd_data.continuous).model_dump()
    inputs["settings"].update(settings)
    return inputs


@pytest.mark.django_db
class TestSessionBmd2Serializer:
    def test_read(self, bmd_data, legacy_session):
        data = serializers.SessionBmd2Serializer(legacy_session).data
        defaults = constants.bmds2_defaults()
        assert data["id"] == legacy_session.id
        assert data["version"] == "BMDS270"
        assert data["endpoint"] == bmd_data.continuous.id
        assert data["logic"] == defaults["logic"]
        assert data["model_options"] == defaults["model_options"]["C"]
        assert data["bmr_options"] == defaults["bmr_options"]["C"]
        assert data["is_finished"] is False

    def test_dichotomous_cancer_uses_dichotomous_options(self, bmd_data, legacy_session):
        legacy_session.endpoint = bmd_data.dichotomous_cancer
        legacy_session.save()
        data = serializers.SessionBmd2Serializer(legacy_session).data
        defaults = constants.bmds2_defaults()
        assert data["model_options"] == defaults["model_options"]["D"]
        assert data["bmr_options"] == defaults["bmr_options"]["D"]


@pytest.mark.django_db
class TestSessionBmd3Serializer:
    def test_read(self, bmd_data, executed):
        data = serializers.SessionBmd3Serializer(executed).data
        assert data["id"] == executed.id
        assert data["url_api"] == executed.get_api_url()
        assert data["url_execute_status"] == executed.get_execute_status_url()
        assert data["input_options"] == constants.get_input_options("C")
        assert data["endpoint"]["id"] == bmd_data.continuous.id
        assert data["is_finished"] is True
        assert data["inputs"]["dtype"] == "C"
        assert len(data["outputs"]["models"]) == 7
        assert data["selected"]["version"] == 2

    def test_not_executed(self, session):
        data = serializers.SessionBmd3Serializer(session).data
        assert data["is_finished"] is False
        assert data["outputs"] == {}


@pytest.mark.django_db
class TestSessionBmd3StatusSerializer:
    def test_fields(self, executed):
        data = serializers.SessionBmd3StatusSerializer(executed).data
        assert set(data) == {"id", "is_finished", "date_executed", "created", "last_updated"}
        assert data["is_finished"] is True


@pytest.mark.django_db
class TestSessionBmdUpdateSerializer:
    def test_outputs_read_only(self, session):
        serializer = serializers.SessionBmdUpdateSerializer(
            session, data={"outputs": {"a": 1}}, partial=True
        )
        assert serializer.is_valid(), serializer.errors
        assert "outputs" not in serializer.validated_data

    def test_valid_inputs(self, bmd_data, session):
        data = {"inputs": inputs_payload(bmd_data, bmr_value=0.5)}
        serializer = serializers.SessionBmdUpdateSerializer(session, data=data, partial=True)
        assert serializer.is_valid(), serializer.errors

    @pytest.mark.parametrize(
        "inputs",
        [
            {},
            {"version": 2, "dtype": "C", "settings": {"bmr_value": -1}},
            {"version": 1, "dtype": "C", "settings": {"dose_units_id": 1}},
            {"version": 2, "dtype": "X", "settings": {"dose_units_id": 1}},
        ],
    )
    def test_invalid_inputs(self, session, inputs):
        serializer = serializers.SessionBmdUpdateSerializer(
            session, data={"inputs": inputs}, partial=True
        )
        assert not serializer.is_valid()
        assert "inputs" in serializer.errors

    def test_valid_selected(self, session):
        selected = constants.SelectedModel(model_index=1, model="Hill").model_dump(by_alias=True)
        serializer = serializers.SessionBmdUpdateSerializer(
            session, data={"selected": selected}, partial=True
        )
        assert serializer.is_valid(), serializer.errors

    @pytest.mark.parametrize("selected", [{"version": 1}, {"model_index": "x"}])
    def test_invalid_selected(self, session, selected):
        serializer = serializers.SessionBmdUpdateSerializer(
            session, data={"selected": selected}, partial=True
        )
        assert not serializer.is_valid()
        assert "selected" in serializer.errors

    def test_validators_raise(self, session):
        serializer = serializers.SessionBmdUpdateSerializer(session)
        with pytest.raises(DrfValidationError):
            serializer.validate_inputs({})
        with pytest.raises(DrfValidationError):
            serializer.validate_selected({"version": 1})

    def test_save_and_execute(self, bmd_data, executed, celery_eager):
        # execution resets and then re-executes with the new settings
        executed.set_selected_model(constants.SelectedModel(model_index=1))
        executed.save()
        other_units = bmd_data.other_units
        data = {"inputs": inputs_payload(bmd_data, dose_units_id=other_units.id, bmr_value=2)}
        serializer = serializers.SessionBmdUpdateSerializer(executed, data=data, partial=True)
        assert serializer.is_valid(), serializer.errors
        serializer.save_and_execute()

        executed.refresh_from_db()
        assert executed.dose_units_id == other_units.id
        assert executed.get_settings().settings.bmr_value == 2
        assert executed.has_results
        assert executed.active is False
        assert executed.selected == constants.SelectedModel().model_dump(by_alias=True)
        assert {m["settings"]["bmr"] for m in executed.outputs["models"]} == {2}

    def test_select(self, bmd_data, executed):
        other = Session.create_new(bmd_data.continuous)
        other.active = True
        other.save()
        selected = constants.SelectedModel(model_index=2, model="Hill", notes="notes!")
        data = {"selected": selected.model_dump(by_alias=True)}
        serializer = serializers.SessionBmdUpdateSerializer(executed, data=data, partial=True)
        assert serializer.is_valid(), serializer.errors
        serializer.select()

        executed.refresh_from_db()
        other.refresh_from_db()
        assert executed.active is True
        assert other.active is False
        assert executed.selected["model_index"] == 2
        assert executed.selected["model"] == "Hill"
        assert executed.outputs["selected"] == {"model_index": 2, "notes": "notes!"}

    def test_select_does_not_deactivate_other_endpoints(self, bmd_data, executed):
        other = baker.make(
            "bmd.Session",
            endpoint=bmd_data.dichotomous,
            dose_units=bmd_data.dose_units,
            version="25.1",
            active=True,
        )
        selected = constants.SelectedModel(model_index=1).model_dump(by_alias=True)
        serializer = serializers.SessionBmdUpdateSerializer(
            executed, data={"selected": selected}, partial=True
        )
        assert serializer.is_valid(), serializer.errors
        serializer.select()
        other.refresh_from_db()
        assert other.active is True
