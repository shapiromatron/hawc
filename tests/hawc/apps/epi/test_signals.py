import pytest
from django.core.cache import cache
from model_bakery import baker

from hawc.apps.epi import constants, models, serializers  # noqa: F401  (registers serializers)

from .cache_fixtures import locmem_cache  # noqa: F401

pytestmark = pytest.mark.usefixtures("locmem_cache")


def _is_cached(outcome) -> bool:
    name = f"hawc.apps.epi.models.Outcome.{outcome.id}"
    return cache.get(name) is not None and cache.get(f"{name}.json") is not None


@pytest.fixture
def cached(epi_data):
    """The outcome in epi_data is cached, as is an unrelated outcome in another population."""
    unrelated_population = baker.make("epi.StudyPopulation", study=epi_data.study)
    unrelated = baker.make(
        "epi.Outcome", assessment=epi_data.assessment, study_population=unrelated_population
    )
    for outcome in (epi_data.outcome, unrelated):
        outcome.get_json()
        assert _is_cached(outcome)
    return unrelated


@pytest.mark.django_db
class TestInvalidateOutcomeCache:
    @pytest.mark.parametrize(
        "attr",
        [
            "study_population",
            "comparison_set",
            "exposure",
            "group_1",
            "outcome",
            "result",
        ],
    )
    def test_save(self, epi_data, cached, attr):
        getattr(epi_data, attr).save()
        assert not _is_cached(epi_data.outcome)
        assert _is_cached(cached)

    def test_save_group_result(self, epi_data, cached):
        epi_data.group_results[0].save()
        assert not _is_cached(epi_data.outcome)
        assert _is_cached(cached)

    @pytest.mark.parametrize(
        "attr",
        [
            "exposure",
            "group_2",
            "comparison_set",
            "result",
            "outcome",
            "study_population",
        ],
    )
    def test_delete(self, epi_data, cached, attr):
        getattr(epi_data, attr).delete()
        assert not _is_cached(epi_data.outcome)
        assert _is_cached(cached)

    def test_delete_group_result(self, epi_data, cached):
        epi_data.group_results[0].delete()
        assert not _is_cached(epi_data.outcome)
        assert _is_cached(cached)

    def test_unrelated_save_keeps_cache(self, epi_data, cached):
        other_set = baker.make(
            "epi.ComparisonSet",
            study_population=cached.study_population,
            outcome=None,
            exposure=None,
        )
        other_set.save()
        assert _is_cached(epi_data.outcome)
        assert _is_cached(cached)


@pytest.mark.django_db
class TestModifyGroupResult:
    def test_created_for_each_result(self, epi_data):
        second = baker.make(
            "epi.Result",
            outcome=epi_data.outcome,
            comparison_set=epi_data.comparison_set,
            metric=epi_data.metric,
        )
        group = models.Group.objects.create(
            comparison_set=epi_data.comparison_set, group_id=2, name="Highest"
        )
        created = models.GroupResult.objects.filter(group=group)
        assert {gr.result_id for gr in created} == {epi_data.result.id, second.id}
        # new group results are never a main finding
        assert not any(gr.is_main_finding for gr in created)
        assert {gr.main_finding_support for gr in created} == {constants.MainFinding.I}

    def test_not_created_for_other_comparison_sets(self, epi_data):
        other_set = baker.make(
            "epi.ComparisonSet",
            study_population=epi_data.study_population,
            outcome=None,
            exposure=None,
        )
        group = models.Group.objects.create(comparison_set=other_set, group_id=0, name="Group")
        assert not models.GroupResult.objects.filter(group=group).exists()
        assert models.GroupResult.objects.filter(result=epi_data.result).count() == 2

    def test_update_does_not_create(self, epi_data):
        before = models.GroupResult.objects.filter(result=epi_data.result).count()
        epi_data.group_1.name = "Changed"
        epi_data.group_1.save()
        assert models.GroupResult.objects.filter(result=epi_data.result).count() == before
