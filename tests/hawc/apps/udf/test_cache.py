import pytest
from django.core.cache import cache
from model_bakery import baker

from hawc.apps.animal.models import Endpoint
from hawc.apps.study.models import Study
from hawc.apps.udf import cache as udf_cache

from .data import build_udf_data


@pytest.mark.django_db
class TestUDFCache:
    def test_get_model_binding(self, udf_data):
        binding = udf_cache.UDFCache.get_model_binding(udf_data.assessment, Study)
        assert binding == udf_data.model_binding

    def test_get_model_binding_none(self, udf_data):
        assert udf_cache.UDFCache.get_model_binding(udf_data.assessment, Endpoint) is None

    def test_get_model_binding_is_cached(self, udf_data, django_assert_num_queries):
        udf_cache.UDFCache.get_model_binding(udf_data.assessment, Study)
        with django_assert_num_queries(0):
            udf_cache.UDFCache.get_model_binding(udf_data.assessment, Study)

    def test_other_assessment_not_shared(self, udf_data):
        other = build_udf_data()
        assert udf_cache.UDFCache.get_model_binding(udf_data.assessment, Study) != (
            udf_cache.UDFCache.get_model_binding(other.assessment, Study)
        )

    def test_clear_model_binding_cache(self, udf_data):
        binding = udf_cache.UDFCache.get_model_binding(udf_data.assessment, Study)
        key = udf_cache._get_mb_cache_key(udf_data.assessment, binding.content_type)
        assert cache.get(key) is not None
        udf_cache.UDFCache.clear_model_binding_cache(binding)
        assert cache.get(key) is None


@pytest.mark.django_db
class TestTagCache:
    def test_get_forms(self, udf_data):
        forms = udf_cache.TagCache.get_forms(udf_data.assessment)
        assert list(forms) == [udf_data.tag.id]
        assert f'name="{udf_data.tag.id}-field1"' in forms[udf_data.tag.id]

    def test_get_forms_empty(self, db):
        assessment = baker.make("assessment.Assessment")
        assert udf_cache.TagCache.get_forms(assessment) == {}

    def test_is_cached_and_cleared(self, udf_data):
        udf_cache.TagCache.get_forms(udf_data.assessment)
        key = udf_cache._get_tag_cache_key(udf_data.assessment.id)
        assert cache.get(key) is not None
        udf_cache.TagCache.clear(udf_data.assessment.id)
        assert cache.get(key) is None
