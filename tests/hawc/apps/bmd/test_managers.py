import pytest
from model_bakery import baker

from hawc.apps.bmd import models


@pytest.mark.django_db
def test_assessment_filter(bmd_sessions, bmd_data):
    other = baker.make("bmd.Session")
    qs = models.Session.objects.assessment_qs(bmd_data.assessment.id)
    assert bmd_sessions.dichotomous in qs
    assert bmd_sessions.legacy in qs
    assert other not in qs
