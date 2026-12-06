import pytest
from django.core.cache import cache

from hawc.apps.animal.models import Endpoint
from hawc.apps.bmd.models import Session
from hawc.apps.common.helper import SerializerHelper


@pytest.mark.django_db
class TestSessionSignals:
    @pytest.fixture
    def cache_key(self, bmd_data):
        bmd_data.continuous.get_json()
        key = SerializerHelper._get_cache_name(Endpoint, bmd_data.continuous.id)
        assert cache.get(key) is not None
        return key

    def test_create(self, bmd_data, cache_key):
        Session.create_new(bmd_data.continuous)
        assert cache.get(cache_key) is None

    def test_save(self, session, bmd_data, cache_key):
        session.save()
        assert cache.get(cache_key) is None

    def test_delete(self, session, bmd_data, cache_key):
        session.delete()
        assert cache.get(cache_key) is None

    def test_other_endpoint_cache_kept(self, session, bmd_data, cache_key):
        bmd_data.dichotomous.get_json()
        other_key = SerializerHelper._get_cache_name(Endpoint, bmd_data.dichotomous.id)
        session.save()
        assert cache.get(other_key) is not None

    def test_cached_endpoint_includes_active_sessions(self, session, bmd_data):
        # an active session is included in the serialized endpoint; it must not be stale
        assert bmd_data.continuous.get_json(json_encode=False)["bmds"] == []
        session.active = True
        session.save()
        (selected,) = Endpoint.objects.get(id=bmd_data.continuous.id).get_json(json_encode=False)[
            "bmds"
        ]
        assert selected["endpoint_id"] == bmd_data.continuous.id
