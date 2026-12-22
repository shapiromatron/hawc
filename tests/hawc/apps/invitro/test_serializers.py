import pytest
from model_bakery import baker

from hawc.apps.invitro import models, serializers


@pytest.mark.django_db
class TestIVCellTypeSerializer:
    def test_representation(self, iv_data):
        data = serializers.IVCellTypeSerializer(iv_data.cell_type).data
        assert data["title"] == "HeLa human cervix"
        assert data["url"] == iv_data.cell_type.get_absolute_url()
        assert data["url_update"] == iv_data.cell_type.get_update_url()
        assert data["url_delete"] == iv_data.cell_type.get_delete_url()
        assert data["sex"] == "Female"
        assert data["sex_symbol"] == "♀"
        assert data["culture_type"] == "Immortalized cell line"


@pytest.mark.django_db
class TestIVExperimentSerializer:
    def test_representation(self, iv_data):
        data = serializers.IVExperimentSerializer(iv_data.experiment).data
        assert data["name"] == "Experiment 1"
        assert data["url"] == iv_data.experiment.get_absolute_url()
        assert data["metabolic_activation"] == "without metabolic activation"
        assert data["cell_type"]["cell_type"] == "HeLa"
        assert data["study"]["short_citation"] == "Foo et al. 2020"

    def test_full_representation(self, iv_data):
        data = serializers.IVExperimentSerializerFull(iv_data.experiment).data
        assert data["url_update"] == iv_data.experiment.get_update_url()
        assert data["url_delete"] == iv_data.experiment.get_delete_url()
        assert data["url_create_endpoint"] == iv_data.experiment.get_endpoint_create_url()
        assert [endpoint["id"] for endpoint in data["endpoints"]] == [iv_data.endpoint.id]


@pytest.mark.django_db
class TestIVChemicalSerializer:
    def test_representation(self, iv_data):
        data = serializers.IVChemicalSerializer(iv_data.chemical).data
        assert data["name"] == "Bisphenol A"
        assert data["url"] == iv_data.chemical.get_absolute_url()
        assert data["url_update"] == iv_data.chemical.get_update_url()
        assert data["url_delete"] == iv_data.chemical.get_delete_url()
        assert data["dtxsid"]["dtxsid"] == iv_data.dtxsid.dtxsid
        assert data["study"]["id"] == iv_data.study.id


@pytest.mark.django_db
class TestIVEndpointGroupSerializer:
    def test_representation(self, iv_data):
        group = baker.make(
            "invitro.IVEndpointGroup",
            endpoint=iv_data.endpoint,
            dose_group_id=3,
            dose=1000,
            difference_control="+",
            significant_control="si",
            cytotoxicity_observed=True,
            precipitation_observed=False,
        )
        data = serializers.IVEndpointGroupSerializer(group).data
        assert data["difference_control"] == "increase"
        assert data["difference_control_symbol"] == "↑"
        assert data["significant_control"] == "p ≤ 0.05"
        assert data["cytotoxicity_observed"] == "observed"
        assert data["precipitation_observed"] == "not observed"

    def test_not_reported(self, iv_data):
        data = serializers.IVEndpointGroupSerializer(iv_data.groups[0]).data
        assert data["cytotoxicity_observed"] == "not reported"


@pytest.mark.django_db
class TestIVEndpointCategorySerializers:
    def test_tree_serializer(self, iv_data):
        data = serializers.IVEndpointCategorySerializer(iv_data.category).data
        assert data == {"id": iv_data.category.id, "name": "Category 1"}

    def test_list_serializer(self, iv_data):
        data = serializers.IVEndpointCategory(iv_data.category).data
        assert data == {"names": ["Category 1"]}


@pytest.mark.django_db
class TestIVEndpointSerializer:
    def test_representation(self, iv_data):
        data = serializers.IVEndpointSerializer(iv_data.endpoint).data
        assert data["assessment"] == iv_data.assessment.id
        assert data["url"] == iv_data.endpoint.get_absolute_url()
        assert data["url_update"] == iv_data.endpoint.get_update_url()
        assert data["url_delete"] == iv_data.endpoint.get_delete_url()
        assert data["data_type"] == "Continuous"
        assert data["variance_type"] == "SD"
        assert data["observation_time_units"] == "not-reported"
        assert data["monotonicity"] == "--"
        assert data["overall_pattern"] == "not-available"
        assert data["trend_test"] == "not reported"
        assert data["additional_fields"] == {}
        assert data["category"] == {"names": ["Category 1"]}
        assert data["chemical"]["name"] == "Bisphenol A"
        assert data["experiment"]["name"] == "Experiment 1"
        assert [effect["name"] for effect in data["effects"]] == [iv_data.effect_tag.name]
        assert [b["benchmark"] for b in data["benchmarks"]] == ["IC50"]

    def test_groups(self, iv_data):
        groups = serializers.IVEndpointSerializer(iv_data.endpoint).data["groups"]
        assert [group["dose"] for group in groups] == [0.0, 10.0, 100.0]
        # variance is SD, so the standard deviation is the variance
        assert [group["stdev"] for group in groups] == [10.0, 8.0, 5.0]
        # percent control is computed for continuous data
        assert groups[0]["percentControlMean"] == pytest.approx(0)
        assert groups[2]["percentControlMean"] == pytest.approx(-50)

    def test_additional_fields(self, iv_data):
        iv_data.endpoint.additional_fields = '{"key": "value"}'
        data = serializers.IVEndpointSerializer(iv_data.endpoint).data
        assert data["additional_fields"] == {"key": "value"}

    def test_serializer_helper(self, iv_data):
        # serializer is registered so the endpoint can be serialized and cached
        assert iv_data.endpoint.get_json(json_encode=False)["id"] == iv_data.endpoint.id


@pytest.mark.django_db
class TestMiniIVEndpointSerializer:
    def test_representation(self, iv_data):
        data = serializers.MiniIVEndpointSerializer(iv_data.endpoint).data
        assert data["url"] == iv_data.endpoint.get_absolute_url()
        assert data["experiment"] == iv_data.experiment.id
        assert data["category"] == iv_data.category.id
        assert data["chemical"]["name"] == "Bisphenol A"
        assert sorted(data["groups"]) == sorted(group.id for group in iv_data.groups)
        assert data["benchmarks"] == [iv_data.benchmark.id]


@pytest.mark.django_db
class TestCleanupSerializers:
    def test_endpoint(self, iv_data):
        data = serializers.IVEndpointCleanupFieldsSerializer(iv_data.endpoint).data
        assert data["study_short_citation"] == "Foo et al. 2020"
        assert data["name"] == "Endpoint 1"
        assert set(data) == {
            "id",
            "study_short_citation",
            *models.IVEndpoint.TEXT_CLEANUP_FIELDS,
        }

    def test_chemical(self, iv_data):
        data = serializers.IVChemicalCleanupFieldsSerializer(iv_data.chemical).data
        assert data["study_short_citation"] == "Foo et al. 2020"
        assert data["name"] == "Bisphenol A"
        assert set(data) == {
            "id",
            "study_short_citation",
            *models.IVChemical.TEXT_CLEANUP_FIELDS,
        }


class TestFixedParentMixin:
    def test_parent_field_required(self):
        with pytest.raises(TypeError, match="Invalid must define parent_field"):

            class Invalid(serializers.FixedParentMixin):
                pass
