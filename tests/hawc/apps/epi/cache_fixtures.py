import pytest
from django.core.cache import cache


@pytest.fixture
def locmem_cache(settings):
    """Isolate cache from other processes sharing the real cache backend."""
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    cache.clear()
    yield
    cache.clear()
