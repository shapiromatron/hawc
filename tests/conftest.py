import logging
import os
from pathlib import Path
from typing import NamedTuple

import pytest
import requests
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection, connections
from requests.adapters import HTTPAdapter

CI = os.environ.get("CI") == "true"


class UserCredential(NamedTuple):
    email: str
    password: str


class Keys:
    """
    Lookup to test specific objects in the text-fixture.
    """

    def __init__(self):
        self.assessment_working = 1
        self.assessment_final = 2
        self.assessment_client = 3
        self.assessment_keys = [1, 2]
        self.assessment_conflict_resolution = 4

        self.dataset_final = 2
        self.dataset_working = 1
        self.dataset_unpublished = 3

        self.study_working = 1
        self.study_final_bioassay = 7

        self.reference_linked = 1
        self.reference_unlinked = 3

        self.reference_untagged = 9
        self.reference_tag_conflict = 10
        self.reference_tagged = 11

        self.animal_group_working = 1
        self.endpoint_working = 1

        self.riskofbias_assessment_working_metric_ids = [1, 2]

        self.visual_heatmap = 1
        self.visual_barchart = 2

        self.pm_user = UserCredential("pm@hawcproject.org", "pw")
        self.pm_user_id = 2

        self.eco_design = 1

        self.epiv2_design = 1


_keys = Keys()


@pytest.fixture(scope="session", autouse=True)
def test_db(request, django_db_blocker):
    """Load the fixture database only when the selected tests use the database."""
    if not any(item.get_closest_marker("django_db") for item in request.session.items):
        return

    request.getfixturevalue("django_db_setup")
    logging.info("Loading db fixture...")
    with django_db_blocker.unblock():
        call_command("load_test_db")

        with connections["default"].cursor() as cursor:
            # since we skip migrations, apply lit.0015_unaccent manually
            cursor.execute("CREATE EXTENSION IF NOT EXISTS unaccent;")


@pytest.fixture(autouse=True)
def clear_cache():
    """Cached data is process-wide and isn't rolled back with the database; don't leak it."""
    cache.clear()


@pytest.fixture
def redis_cache(settings):
    """Use a redis cache instead of the default in-memory cache; skipped if redis isn't available.

    Redis is shared between pytest-xdist workers, so keys are prefixed by worker and only those
    keys are removed; never call `cache.clear()` here, which would flush the entire redis database.
    """
    location = os.environ.get("DJANGO_CACHE_LOCATION")
    if not location:
        pytest.skip("redis cache required; set DJANGO_CACHE_LOCATION")

    prefix = os.environ.get("PYTEST_XDIST_WORKER", "test")
    settings.CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": location,
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
            "KEY_PREFIX": prefix,
            "TIMEOUT": 60 * 10,
        }
    }
    cache.delete_pattern("*")
    yield cache
    cache.delete_pattern("*")


@pytest.fixture
def db_keys():
    return _keys


@pytest.fixture
def set_db_keys(request):
    request.cls.db_keys = _keys


@pytest.fixture(scope="session")
def vcr_config():
    return {
        "filter_headers": [("authorization", "<omitted>"), ("x-api-key", "<omitted>")],
        "filter_post_data_parameters": [("api_key", "<omitted>")],
        "ignore_localhost": True,
    }


@pytest.fixture(scope="module")
def vcr_cassette_dir(request):
    cassette_dir = Path(__file__).parent.absolute() / "data/cassettes" / request.module.__name__
    return str(cassette_dir)


@pytest.fixture
def materialized_views(db):
    """Create materialized views in the test transaction; call the returned function to refresh."""
    views = list(apps.get_app_config("materialized").get_models())
    for view in views:
        view.drop()
        view.create()

    def refresh():
        with connection.cursor() as cursor:
            for view in views:
                # non-concurrent refresh; concurrent refresh doesn't see rows from this transaction
                cursor.execute(f"REFRESH MATERIALIZED VIEW {view._meta.db_table}")

    return refresh


@pytest.fixture
def pm_user():
    return get_user_model().objects.get(email="pm@hawcproject.org")


@pytest.fixture(scope="session")
def rewrite_data_files():
    """
    If you're making changes to datasets and it's expected that previously saved data will need to
    be written, then you can set this flag to True and then all saved data will be rewritten.

    Please review changes to ensure they're expected after modifying this flag.

    A test exists in CI to ensure that this flag is set to False on commit.
    """
    return False


@pytest.fixture
def build_response():
    """Factory building a `requests.Response` without making a network request."""

    def factory(text: str = "", status_code: int = 200) -> requests.Response:
        response = requests.Response()
        response.status_code = status_code
        response.encoding = "utf-8"
        response._content = text.encode("utf-8")
        return response

    return factory


@pytest.fixture
def build_session():
    """Factory building a`requests.Session` which replays outcomes instead of using a network."""

    def factory(*outcomes) -> requests.Session:
        session = requests.Session()
        adapter = QueuedAdapter(*outcomes)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    return factory


class QueuedAdapter(HTTPAdapter):
    """A transport adapter which returns (or raises) queued outcomes in order.

    Outcomes are either a `requests.Response` to return, or an exception instance to raise.
    """

    def __init__(self, *outcomes):
        super().__init__()
        self.outcomes = list(outcomes)

    def send(self, request, **kwargs):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        outcome.request = request
        outcome.url = request.url
        return outcome
