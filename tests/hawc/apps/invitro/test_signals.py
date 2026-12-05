import pytest
from django.core.cache import cache

from hawc.apps.common.helper import SerializerHelper
from hawc.apps.invitro import models

from .data import build_invitro_data


def _endpoint_cache_name(endpoint) -> str:
    return SerializerHelper._get_cache_name(models.IVEndpoint, endpoint.id)


@pytest.mark.django_db
class TestInvalidateEndpointCache:
    @pytest.fixture
    def cached(self, iv_data):
        iv_data.endpoint.get_json()
        name = _endpoint_cache_name(iv_data.endpoint)
        assert cache.get(name) is not None
        return name

    @pytest.mark.parametrize(
        "attr", ["chemical", "cell_type", "experiment", "endpoint", "benchmark"]
    )
    def test_save(self, iv_data, cached, attr):
        getattr(iv_data, attr).save()
        assert cache.get(cached) is None

    def test_save_endpoint_group(self, iv_data, cached):
        iv_data.groups[0].save()
        assert cache.get(cached) is None

    def test_delete_benchmark(self, iv_data, cached):
        iv_data.benchmark.delete()
        assert cache.get(cached) is None

    def test_delete_endpoint_group(self, iv_data, cached):
        iv_data.groups[0].delete()
        assert cache.get(cached) is None

    @pytest.mark.parametrize("attr", ["chemical", "experiment", "endpoint"])
    def test_delete(self, iv_data, cached, attr):
        getattr(iv_data, attr).delete()
        assert cache.get(cached) is None

    def test_delete_cell_type(self, iv_data, cached):
        iv_data.cell_type.delete()
        assert cache.get(cached) is None

    def test_other_endpoints_unaffected(self, iv_data, cached):
        other = build_invitro_data()
        other.endpoint.get_json()
        other.chemical.save()
        assert cache.get(cached) is not None
        assert cache.get(_endpoint_cache_name(other.endpoint)) is None


@pytest.mark.django_db
class TestInvalidateCategoryCache:
    def _prime(self, assessment_id):
        models.IVEndpointCategory.get_all_tags(assessment_id)
        key = models.IVEndpointCategory.cache_template_tagtree.format(assessment_id)
        assert cache.get(key) is not None
        return key

    def test_save(self, iv_data):
        key = self._prime(iv_data.assessment.id)
        iv_data.category.name = "Renamed"
        iv_data.category.save()
        assert cache.get(key) is None

    def test_delete(self, iv_data):
        key = self._prime(iv_data.assessment.id)
        iv_data.category.delete()
        assert cache.get(key) is None

    def test_orphaned_node(self, iv_data):
        # treebeard may leave orphans without ancestors; saving one must not raise
        category = models.IVEndpointCategory.objects.get(pk=iv_data.category.pk)
        child = models.IVEndpointCategory.objects.get(pk=category.add_child(name="Child").pk)
        models.IVEndpoint.objects.update(category=None)
        root = models.IVEndpointCategory.get_assessment_root(iv_data.assessment.id)
        ancestors = models.IVEndpointCategory.objects.filter(pk__in=[root.pk, category.pk])
        ancestors._raw_delete("default")
        child.name = "Orphan"
        child.save()
        assert models.IVEndpointCategory.objects.get(pk=child.pk).name == "Orphan"

    def test_root_node(self, iv_data):
        key = self._prime(iv_data.assessment.id)
        root = models.IVEndpointCategory.get_assessment_root(iv_data.assessment.id)
        root.save()  # root nodes belong to an assessment, so also invalidate
        assert cache.get(key) is None
