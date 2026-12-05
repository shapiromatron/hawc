import pytest
from django.core.cache import cache

from hawc.apps.common.helper import SerializerHelper
from hawc.apps.epimeta import models

from .data import build_epimeta_data


def _cache_name(result) -> str:
    return SerializerHelper._get_cache_name(models.MetaResult, result.id)


@pytest.mark.django_db
class TestInvalidateMetaResultCache:
    @pytest.fixture
    def cached(self, meta_data):
        SerializerHelper.get_serialized(meta_data.result)
        name = _cache_name(meta_data.result)
        assert cache.get(name) is not None
        return name

    @pytest.mark.parametrize("attr", ["protocol", "result"])
    def test_save(self, meta_data, cached, attr):
        getattr(meta_data, attr).save()
        assert cache.get(cached) is None

    def test_save_single_result(self, meta_data, cached):
        meta_data.singles[0].save()
        assert cache.get(cached) is None

    def test_delete_single_result(self, meta_data, cached):
        meta_data.singles[0].delete()
        assert cache.get(cached) is None

    def test_delete_result(self, meta_data, cached):
        meta_data.result.delete()
        assert cache.get(cached) is None

    def test_delete_protocol(self, meta_data, cached):
        meta_data.protocol.delete()
        assert cache.get(cached) is None

    def test_other_results_not_invalidated(self, meta_data, cached):
        other = build_epimeta_data()
        SerializerHelper.get_serialized(other.result)
        other_name = _cache_name(other.result)
        meta_data.singles[0].save()
        assert cache.get(cached) is None
        assert cache.get(other_name) is not None
