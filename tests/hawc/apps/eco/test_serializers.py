import pytest

from hawc.apps.eco import serializers


@pytest.mark.django_db
class TestCleanupSerializers:
    @pytest.mark.parametrize(
        ("serializer", "attr", "expected_field"),
        [
            (serializers.DesignCleanupSerializer, "design", "habitats_as_reported"),
            (serializers.CauseCleanupSerializer, "cause", "species"),
            (serializers.EffectCleanupSerializer, "effect", "units"),
            (serializers.ResultCleanupSerializer, "result", "modifying_factors"),
        ],
    )
    def test_serialization(self, eco_data, serializer, attr, expected_field):
        item = getattr(eco_data, attr)
        data = serializer(item).data
        assert data["id"] == item.id
        assert data["study_short_citation"] == "Foo et al. 2020"
        assert expected_field in data
        assert set(data) == {
            "id",
            "study_short_citation",
            *serializer.Meta.model.TEXT_CLEANUP_FIELDS,
        }
