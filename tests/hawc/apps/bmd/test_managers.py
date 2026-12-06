import pytest
from model_bakery import baker

from hawc.apps.bmd import managers
from hawc.apps.bmd.models import Session

from .data import build_bmd_data


@pytest.mark.django_db
class TestSessionManager:
    def test_assessment_qs(self, bmd_data, session):
        other = Session.create_new(build_bmd_data().continuous)
        assert isinstance(Session.objects, managers.SessionManager)
        assert list(Session.objects.assessment_qs(bmd_data.assessment.id)) == [session]
        assert list(Session.objects.assessment_qs(other.endpoint.assessment_id)) == [other]
        assert Session.objects.assessment_qs(baker.make("assessment.Assessment").id).count() == 0
        assert set(Session.objects.get_qs()) == {session, other}
