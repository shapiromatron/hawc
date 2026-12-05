import pytest
from django.core.cache import cache
from django.urls import reverse
from model_bakery import baker

from hawc.apps.common.helper import SerializerHelper
from hawc.apps.epimeta import models


@pytest.mark.django_db
class TestMetaProtocol:
    def test_str_and_urls(self, meta_data):
        protocol = meta_data.protocol
        assert str(protocol) == "Protocol 1"
        assert protocol.get_absolute_url() == reverse("meta:protocol_detail", args=(protocol.id,))
        assert protocol.get_study() == meta_data.study
        assert protocol.get_assessment() == meta_data.assessment

    def test_criteria(self, meta_data):
        protocol = meta_data.protocol
        assert list(protocol.inclusion_criteria.all()) == [meta_data.inclusion]
        assert list(protocol.exclusion_criteria.all()) == [meta_data.exclusion]

    def test_ordering(self, meta_data):
        baker.make("epimeta.MetaProtocol", study=meta_data.study, name="A protocol")
        names = [p.name for p in models.MetaProtocol.objects.all()]
        assert names == ["A protocol", "Protocol 1"]


@pytest.mark.django_db
class TestMetaResult:
    def test_str_and_urls(self, meta_data):
        result = meta_data.result
        assert str(result) == "Result 1"
        assert result.get_absolute_url() == reverse("meta:result_detail", args=(result.id,))
        assert result.get_study() == meta_data.study
        assert result.get_assessment() == meta_data.assessment

    @pytest.mark.parametrize(
        ("estimate", "lower_ci", "upper_ci", "expected"),
        [
            (1.5, 1.1, 2.0, "1.5 (1.1, 2.0)"),
            (1.5, None, None, "1.5"),
            (1.5, 1.1, None, "1.5"),
            (0, 1.1, 2.0, "- (1.1, 2.0)"),
            (0, 0, 0, "-"),
        ],
    )
    def test_estimate_formatted(self, estimate, lower_ci, upper_ci, expected):
        result = models.MetaResult(estimate=estimate, lower_ci=lower_ci, upper_ci=upper_ci)
        assert result.estimate_formatted == expected

    def test_delete_caches(self, meta_data):
        result = meta_data.result
        SerializerHelper.get_serialized(result, json=True)
        name = SerializerHelper._get_cache_name(models.MetaResult, result.id)
        assert cache.get(name) is not None
        models.MetaResult.delete_caches([result.id])
        assert cache.get(name) is None

    def test_adjustment_factors(self, meta_data):
        assert list(meta_data.result.adjustment_factors.all()) == [meta_data.factor]


@pytest.mark.django_db
class TestSingleResult:
    def test_str(self, meta_data):
        assert str(meta_data.singles[0]) == "Single 1"

    def test_get_study(self, meta_data):
        # the study of a single result is the meta-analysis study, not the referenced study
        assert meta_data.singles[0].get_study() == meta_data.study

    @pytest.mark.parametrize(
        ("estimate", "lower_ci", "upper_ci", "expected"),
        [
            (1.4, 1.0, 1.9, "1.4 (1.0, 1.9)"),
            (None, None, None, "-"),
            (1.4, None, 1.9, "1.4"),
        ],
    )
    def test_estimate_formatted(self, estimate, lower_ci, upper_ci, expected):
        single = models.SingleResult(estimate=estimate, lower_ci=lower_ci, upper_ci=upper_ci)
        assert single.estimate_formatted == expected

    def test_study_set_null_on_delete(self, meta_data):
        meta_data.single_study.delete()
        single = models.SingleResult.objects.get(id=meta_data.singles[0].id)
        assert single.study is None

    def test_cascade(self, meta_data):
        meta_data.protocol.delete()
        assert models.MetaResult.objects.count() == 0
        assert models.SingleResult.objects.count() == 0
