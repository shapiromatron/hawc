import pytest

from hawc.apps.common.helper import SerializerHelper
from hawc.apps.epimeta import serializers


@pytest.mark.django_db
class TestSerializers:
    def test_single_result(self, meta_data):
        data = serializers.SingleResultSerializer(meta_data.singles[0]).data
        assert data["meta_result"] == meta_data.result.id
        assert data["estimateFormatted"] == "1.4 (1.0, 1.9)"
        assert data["study"]["short_citation"] == "Bar et al. 2019"

    def test_single_result_without_study(self, meta_data):
        data = serializers.SingleResultSerializer(meta_data.singles[1]).data
        assert data["study"] is None

    def test_meta_result_link(self, meta_data):
        data = serializers.MetaResultLinkSerializer(meta_data.result).data
        assert dict(data) == {
            "id": meta_data.result.id,
            "label": "Result 1",
            "url": meta_data.result.get_absolute_url(),
        }

    def test_protocol(self, meta_data):
        data = serializers.MetaProtocolSerializer(meta_data.protocol).data
        assert data["protocol_type"] == "Meta-analysis"
        assert data["lit_search_strategy"] == "Systematic"
        assert data["inclusion_criteria"] == ["Included in humans"]
        assert data["exclusion_criteria"] == ["Review article"]
        assert data["url"] == meta_data.protocol.get_absolute_url()
        assert [r["label"] for r in data["results"]] == ["Result 1"]
        assert data["study"]["id"] == meta_data.study.id

    def test_meta_result(self, meta_data):
        data = serializers.MetaResultSerializer(meta_data.result).data
        assert data["estimateFormatted"] == "1.5 (1.1, 2.0)"
        assert data["url"] == meta_data.result.get_absolute_url()
        assert data["metric"]["metric"] == "relative risk"
        assert data["adjustment_factors"] == ["Age"]
        assert [s["exposure_name"] for s in data["single_results"]] == ["Single 1", "Single 2"]
        assert data["protocol"]["name"] == "Protocol 1"

    def test_registered(self, meta_data):
        for obj in (meta_data.protocol, meta_data.result):
            assert SerializerHelper.get_serialized(obj, json=False)["id"] == obj.id
