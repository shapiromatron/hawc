def test_worker_healthcheck(healthcheck, monkeypatch):
    # no data; should be an error
    assert healthcheck.healthy() is False
    assert healthcheck.series().size == 0

    # has recent data; should be healthy
    monkeypatch.setattr(healthcheck, "MAX_SIZE", 5)
    for _i in range(healthcheck.MAX_SIZE + 2):
        healthcheck.push()
    assert healthcheck.healthy() is True

    # set an old date; should fail
    healthcheck.clear()
    conn = healthcheck._get_conn()
    conn.lpush(healthcheck.KEY, 915148800.000000)  # party like its ...
    assert healthcheck.healthy() is False
