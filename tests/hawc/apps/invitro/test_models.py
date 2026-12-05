import pytest
from django.core.cache import cache
from model_bakery import baker

from hawc.apps.common.helper import SerializerHelper
from hawc.apps.invitro import models


@pytest.mark.django_db
class TestIVChemical:
    def test_str_and_relations(self, iv_data):
        chemical = iv_data.chemical
        assert str(chemical) == "Bisphenol A"
        assert chemical.get_study() == iv_data.study
        assert chemical.get_assessment() == iv_data.assessment

    def test_urls(self, iv_data):
        pk = iv_data.chemical.pk
        assert iv_data.chemical.get_absolute_url() == f"/in-vitro/chemical/{pk}/"
        assert iv_data.chemical.get_update_url() == f"/in-vitro/chemical/{pk}/update/"
        assert iv_data.chemical.get_delete_url() == f"/in-vitro/chemical/{pk}/delete/"

    def test_delete_caches(self, iv_data):
        endpoint = iv_data.endpoint
        endpoint.get_json()
        name = SerializerHelper._get_cache_name(models.IVEndpoint, endpoint.id)
        assert cache.get(name) is not None
        models.IVChemical.delete_caches([iv_data.chemical.id])
        assert cache.get(name) is None


@pytest.mark.django_db
class TestIVCellType:
    def test_str_and_relations(self, iv_data):
        cell_type = iv_data.cell_type
        assert str(cell_type) == "HeLa human cervix"
        assert cell_type.get_study() == iv_data.study
        assert cell_type.get_assessment() == iv_data.assessment

    def test_urls(self, iv_data):
        pk = iv_data.cell_type.pk
        assert iv_data.cell_type.get_absolute_url() == f"/in-vitro/cell-type/{pk}/"
        assert iv_data.cell_type.get_update_url() == f"/in-vitro/cell-type/{pk}/update/"
        assert iv_data.cell_type.get_delete_url() == f"/in-vitro/cell-type/{pk}/delete/"

    @pytest.mark.parametrize(
        ("sex", "symbol"),
        [("m", "♂"), ("f", "♀"), ("mf", "♂♀"), ("na", "N/A"), ("nr", "not reported")],
    )
    def test_sex_symbol(self, iv_data, sex, symbol):
        iv_data.cell_type.sex = sex
        assert iv_data.cell_type.get_sex_symbol() == symbol


@pytest.mark.django_db
class TestIVExperiment:
    def test_str_and_relations(self, iv_data):
        experiment = iv_data.experiment
        assert str(experiment) == "Experiment 1"
        assert experiment.get_study() == iv_data.study
        assert experiment.get_assessment() == iv_data.assessment

    def test_urls(self, iv_data):
        pk = iv_data.experiment.pk
        assert iv_data.experiment.get_absolute_url() == f"/in-vitro/experiment/{pk}/"
        assert iv_data.experiment.get_update_url() == f"/in-vitro/experiment/{pk}/update/"
        assert iv_data.experiment.get_delete_url() == f"/in-vitro/experiment/{pk}/delete/"
        assert (
            iv_data.experiment.get_endpoint_create_url()
            == f"/in-vitro/experiment/{pk}/create-endpoint/"
        )


@pytest.mark.django_db
class TestIVEndpointCategory:
    @pytest.fixture
    def tree(self, iv_data):
        child = iv_data.category.add_child(name="Child")
        grandchild = models.IVEndpointCategory.objects.get(pk=child.pk).add_child(name="Grand")
        return {
            "parent": models.IVEndpointCategory.objects.get(pk=iv_data.category.pk),
            "child": models.IVEndpointCategory.objects.get(pk=child.pk),
            "grandchild": models.IVEndpointCategory.objects.get(pk=grandchild.pk),
        }

    def test_str(self, iv_data):
        assert str(iv_data.category) == "Category 1"

    def test_list_representation(self, tree):
        assert tree["parent"].get_list_representation() == ["Category 1"]
        assert tree["grandchild"].get_list_representation() == ["Category 1", "Child", "Grand"]

    def test_choice_label(self, tree):
        # root is depth 1; labels are indented relative to the first level below it
        assert tree["parent"].choice_label == "Category 1"
        assert tree["child"].choice_label == ". Child"
        assert tree["grandchild"].choice_label == ". . Grand"
        assert tree["child"].get_choice_representation() == (tree["child"].id, ". Child")

    def test_get_choices(self, iv_data, tree):
        assessment_id = iv_data.assessment.id
        assert models.IVEndpointCategory.get_choices(assessment_id) == [
            (tree["parent"].id, "Category 1"),
            (tree["child"].id, ". Child"),
            (tree["grandchild"].id, ". . Grand"),
        ]


@pytest.mark.django_db
class TestIVEndpoint:
    def test_urls(self, iv_data):
        pk = iv_data.endpoint.pk
        assert iv_data.endpoint.get_absolute_url() == f"/in-vitro/endpoint/{pk}/"
        assert iv_data.endpoint.get_update_url() == f"/in-vitro/endpoint/{pk}/update/"
        assert iv_data.endpoint.get_delete_url() == f"/in-vitro/endpoint/{pk}/delete/"

    def test_get_json(self, iv_data):
        endpoint = iv_data.endpoint
        as_json = endpoint.get_json()
        assert isinstance(as_json, str)
        assert '"Endpoint 1"' in as_json
        assert endpoint.get_json(json_encode=False)["id"] == endpoint.id

    def test_delete_caches(self, iv_data):
        endpoint = iv_data.endpoint
        endpoint.get_json()
        name = SerializerHelper._get_cache_name(models.IVEndpoint, endpoint.id)
        assert cache.get(name) is not None
        models.IVEndpoint.delete_caches([endpoint.id])
        assert cache.get(name) is None

    def test_max_dose_count(self, iv_data):
        assert models.IVEndpoint.max_dose_count(models.IVEndpoint.objects.all()) == 3
        assert models.IVEndpoint.max_dose_count(models.IVEndpoint.objects.none()) == 0

    def test_max_benchmark_count(self, iv_data):
        baker.make("invitro.IVBenchmark", endpoint=iv_data.endpoint, benchmark="IC10", value=1)
        assert models.IVEndpoint.max_benchmark_count(models.IVEndpoint.objects.all()) == 2
        assert models.IVEndpoint.max_benchmark_count(models.IVEndpoint.objects.none()) == 0


@pytest.mark.django_db
class TestIVEndpointGroup:
    def test_ordering(self, iv_data):
        doses = [group.dose for group in models.IVEndpointGroup.objects.all()]
        assert doses == [0.0, 10.0, 100.0]

    @pytest.mark.parametrize(
        ("value", "symbol"), [("nc", "↔"), ("-", "↓"), ("+", "↑"), ("nt", "NT")]
    )
    def test_difference_control_symbol(self, iv_data, value, symbol):
        group = iv_data.groups[0]
        group.difference_control = value
        assert group.difference_control_symbol == symbol


@pytest.mark.django_db
class TestIVBenchmark:
    def test_relation(self, iv_data):
        assert iv_data.benchmark.endpoint == iv_data.endpoint
        assert list(iv_data.endpoint.benchmarks.all()) == [iv_data.benchmark]
