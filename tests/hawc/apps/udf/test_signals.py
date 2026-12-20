import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from model_bakery import baker

from hawc.apps.animal.models import Endpoint
from hawc.apps.study.models import Study
from hawc.apps.udf import cache as udf_cache


@pytest.mark.django_db
class TestModelBindingSignals:
    @pytest.fixture
    def cached_key(self, udf_data):
        udf_cache.UDFCache.get_model_binding(udf_data.assessment, Study)
        key = udf_cache._get_mb_cache_key(udf_data.assessment, udf_data.model_binding.content_type)
        assert cache.get(key) is not None
        return key

    def test_save(self, udf_data, cached_key):
        udf_data.model_binding.save()
        assert cache.get(cached_key) is None

    def test_delete(self, udf_data, cached_key):
        udf_data.model_binding.delete()
        assert cache.get(cached_key) is None

    def test_create_clears_missing_binding(self, udf_data):
        # a cached "no binding" result must not outlive the creation of a binding
        assert udf_cache.UDFCache.get_model_binding(udf_data.assessment, Endpoint) is None
        baker.make(
            "udf.ModelBinding",
            assessment=udf_data.assessment,
            content_type=ContentType.objects.get_for_model(Endpoint),
            form=udf_data.form,
            creator=udf_data.creator,
        )
        assert udf_cache.UDFCache.get_model_binding(udf_data.assessment, Endpoint) is not None


@pytest.mark.django_db
class TestTagBindingSignals:
    @pytest.fixture
    def cached_key(self, udf_data):
        udf_cache.TagCache.get_forms(udf_data.assessment)
        key = udf_cache._get_tag_cache_key(udf_data.assessment.id)
        assert cache.get(key) is not None
        return key

    def test_save(self, udf_data, cached_key):
        udf_data.tag_binding.save()
        assert cache.get(cached_key) is None

    def test_delete(self, udf_data, cached_key):
        udf_data.tag_binding.delete()
        assert cache.get(cached_key) is None
        assert udf_cache.TagCache.get_forms(udf_data.assessment) == {}
