from datetime import timedelta

import pytest
from django.utils import timezone
from model_bakery import baker

from hawc.apps.vocab import serializers
from hawc.apps.vocab.models import Term


@pytest.mark.django_db
class TestTermSerializer:
    def test_bulk_create(self, ehv):
        data = [
            {"uid": 100, "name": "term 1", "type": 1, "parent_id": ehv.system.id},
            {"uid": 101, "name": "term 2", "type": 1, "deprecated": True},
            {"uid": 102, "name": "term 3", "type": 1, "deprecated": False},
        ]
        ser = serializers.TermSerializer(data=data, many=True)
        assert ser.is_valid(), ser.errors
        first, second, third = ser.save()
        assert first.parent == ehv.system
        assert first.deprecated_on is None
        assert second.deprecated_on is not None
        assert third.deprecated_on is None

    def test_deprecated_is_write_only(self, ehv):
        data = serializers.TermSerializer(ehv.system).data
        assert "deprecated" not in data
        assert "parent_id" not in data
        assert data["parent"] is None

    def test_bulk_update(self, ehv):
        terms = Term.objects.filter(pk__in=[ehv.system.id, ehv.organ.id, ehv.effect.id])
        data = [
            {"id": ehv.system.id, "name": "Renamed", "notes": "new notes", "parent_id": None},
            {"id": ehv.organ.id, "deprecated": True},
            {"id": ehv.effect.id, "name": ehv.effect.name},  # unchanged
        ]
        before = timezone.now() - timedelta(seconds=1)
        ser = serializers.TermSerializer(instance=terms, data=data, many=True, partial=True)
        assert ser.is_valid(), ser.errors
        updated = {term.id: term for term in ser.save()}

        # unchanged terms are not saved
        assert set(updated) == {ehv.system.id, ehv.organ.id}
        assert updated[ehv.system.id].name == "Renamed"
        assert updated[ehv.system.id].notes == "new notes"
        assert updated[ehv.organ.id].deprecated_on > before

    def test_bulk_update_deprecated_unchanged(self, ehv):
        ehv.organ.deprecated_on = timezone.now()
        ehv.organ.save()
        terms = Term.objects.filter(pk=ehv.organ.id)
        data = [{"id": ehv.organ.id, "deprecated": True}]
        ser = serializers.TermSerializer(instance=terms, data=data, many=True, partial=True)
        assert ser.is_valid(), ser.errors
        assert ser.save() == []

    def test_bulk_update_undeprecate(self, ehv):
        ehv.organ.deprecated_on = timezone.now()
        ehv.organ.save()
        terms = Term.objects.filter(pk=ehv.organ.id)
        data = [{"id": ehv.organ.id, "deprecated": False}]
        ser = serializers.TermSerializer(instance=terms, data=data, many=True, partial=True)
        assert ser.is_valid(), ser.errors
        (term,) = ser.save()
        assert term.deprecated_on is None


@pytest.mark.django_db
class TestSimpleTermSerializer:
    def test_fields(self, ehv):
        data = serializers.SimpleTermSerializer(ehv.system).data
        assert dict(data) == {"id": ehv.system.id, "name": "Cardiovascular"}


@pytest.mark.django_db
class TestEntitySerializer:
    def test_existing_entity_is_valid(self):
        baker.make("vocab.Entity", ontology=1, uid="C1")
        ser = serializers.EntitySerializer(data={"ontology": 1, "uid": "C1"})
        assert ser.is_valid(), ser.errors  # unique-together validation is disabled

    def test_invalid_ontology(self):
        ser = serializers.EntitySerializer(data={"ontology": 99, "uid": "C1"})
        assert not ser.is_valid()
        assert "ontology" in ser.errors
