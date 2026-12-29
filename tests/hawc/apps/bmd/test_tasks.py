import pytest

from hawc.apps.bmd import tasks


@pytest.mark.django_db
def test_execute(bmd_sessions):
    session = bmd_sessions.continuous
    tasks.execute(session.id)
    session.refresh_from_db()
    assert session.date_executed is not None
    assert len(session.outputs["models"]) == 7
