import pytest

from hawc.apps.common.diagnostics import worker_healthcheck


@pytest.fixture
def healthcheck(redis_cache, monkeypatch):
    """The worker healthcheck; its raw redis key is unprefixed, so isolate it per xdist worker."""
    prefix = redis_cache.make_key("")
    monkeypatch.setattr(worker_healthcheck, "KEY", f"{prefix}{worker_healthcheck.KEY}")
    worker_healthcheck.clear()
    yield worker_healthcheck
    worker_healthcheck.clear()
