import pytest

from hawc.apps.epi import models


@pytest.mark.django_db
def test_build_epi_data(epi_data):
    d = epi_data
    assert models.GroupResult.objects.filter(result=d.result).count() == 2
    assert d.study_population.inclusion_criteria.get() == d.inclusion
    assert d.study_population.exclusion_criteria.get() == d.exclusion
    assert d.study_population.confounding_criteria.get() == d.confounding
