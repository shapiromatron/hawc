import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command


# TODO - remove after we've removed the db.yaml fixture
@pytest.fixture(scope="module", autouse=True)
def reset_database_after_live_server(django_db_blocker):
    """The live server commits on its own connection; restore the fixture database afterwards.

    Without this, rows created by client tests leak into any tests which run later in the same
    process, such as when tests are distributed across workers by pytest-xdist.
    """
    yield
    with django_db_blocker.unblock():
        ContentType.objects.clear_cache()
        call_command("load_test_db")
