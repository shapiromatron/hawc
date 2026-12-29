import pytest

from hawc.apps.bmd import constants, models, serializers


@pytest.mark.django_db
class TestSessionBmd2Serializer:
    @pytest.mark.parametrize("data_type", ["D", "DC", "C"])
    def test_representation(self, bmd_sessions, data_type):
        session = bmd_sessions.legacy
        session.endpoint.data_type = data_type
        data = serializers.SessionBmd2Serializer(session).data
        assert {"logic", "model_options", "bmr_options"} <= set(data)


@pytest.mark.django_db
class TestSessionBmd3Serializers:
    def test_full(self, bmd_data, bmd_sessions):
        data = serializers.SessionBmd3Serializer(bmd_sessions.dichotomous).data
        assert data["endpoint"]["id"] == bmd_data.dichotomous.id
        assert data["input_options"]["dtype"] == "D"
        assert data["url_api"] == bmd_sessions.dichotomous.get_api_url()

    def test_status(self, bmd_sessions):
        data = serializers.SessionBmd3StatusSerializer(bmd_sessions.dichotomous).data
        assert set(data) == {"id", "is_finished", "date_executed", "created", "last_updated"}


@pytest.mark.django_db
class TestSessionBmdUpdateSerializer:
    def test_validate_inputs(self, bmd_sessions):
        schema = constants.BmdInputSettings.create_default(bmd_sessions.dichotomous.endpoint)
        valid = serializers.SessionBmdUpdateSerializer(data={"inputs": schema.model_dump()})
        assert valid.is_valid() is True
        invalid = serializers.SessionBmdUpdateSerializer(
            data={"inputs": {**schema.model_dump(), "dtype": "Z"}}
        )
        assert invalid.is_valid() is False
        assert "inputs" in invalid.errors

    def test_validate_selected(self):
        schema = constants.SelectedModel()
        valid = serializers.SessionBmdUpdateSerializer(data={"selected": schema.model_dump()})
        assert valid.is_valid() is True
        invalid = serializers.SessionBmdUpdateSerializer(
            data={"selected": {**schema.model_dump(), "model_index": "A"}}
        )
        assert invalid.is_valid() is False
        assert "selected" in invalid.errors

    def test_save_and_execute(self, bmd_sessions, default_inputs):
        session = bmd_sessions.continuous
        default_inputs["settings"]["bmr_value"] = 0.2
        serializer = serializers.SessionBmdUpdateSerializer(
            session, data={"inputs": default_inputs}
        )
        assert serializer.is_valid(), serializer.errors
        serializer.save_and_execute()  # celery runs eagerly in tests
        session.refresh_from_db()
        assert session.inputs["settings"]["bmr_value"] == 0.2
        assert session.date_executed is not None
        assert session.has_results is True

    def test_select(self, bmd_data, bmd_executed):
        other = models.Session.create_new(bmd_data.dichotomous)
        models.Session.objects.filter(id=other.id).update(active=True)
        selected = constants.SelectedModel(model_index=1, notes="hi").model_dump(by_alias=True)
        serializer = serializers.SessionBmdUpdateSerializer(
            bmd_executed, data={"selected": selected}
        )
        assert serializer.is_valid(), serializer.errors
        serializer.select()
        bmd_executed.refresh_from_db()
        other.refresh_from_db()
        assert bmd_executed.active is True
        assert bmd_executed.selected["model_index"] == 1
        assert other.active is False
