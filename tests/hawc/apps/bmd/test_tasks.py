import pytest

from hawc.apps.bmd import tasks


@pytest.mark.django_db
class TestExecute:
    def test_execute(self, session):
        assert session.date_executed is None
        tasks.execute(session.id)
        session.refresh_from_db()
        assert session.date_executed is not None
        assert len(session.outputs["models"]) == 7

    def test_delay(self, session, celery_eager):
        result = tasks.execute.delay(session.id)
        assert result.successful()
        session.refresh_from_db()
        assert session.has_results

    def test_missing_session(self, db):
        with pytest.raises(Exception, match="does not exist"):
            tasks.execute(-1)
