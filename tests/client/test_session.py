import json

import pytest

from hawc_client import HawcClientException, HawcServerException
from hawc_client.session import HawcSession


class TestHawcSession:
    def test_server_error(self, build_response, build_session):
        session = HawcSession("https://hawc.test")
        session._session = build_session(build_response("<h1>secret traceback</h1>", 500))
        with pytest.raises(HawcServerException) as err:
            session.get("https://hawc.test/")
        assert err.value.status_code == 500
        # server response content isn't exposed
        assert str(err.value) == "<500> no additional information provided"

    def test_client_error(self, build_response, build_session):
        session = HawcSession("https://hawc.test")
        session._session = build_session(build_response('{"name": ["Required."]}', 400))
        with pytest.raises(HawcClientException) as err:
            session.post("https://hawc.test/", {})
        assert err.value.status_code == 400
        assert err.value.message == {"name": ["Required."]}
        assert str(err.value) == "<400> {'name': ['Required.']}"

    def test_iter_pages(self, build_response, build_session):
        url = "https://hawc.test/items/"
        pages = [
            {"count": 5, "next": f"{url}?page=2", "results": [1, 2]},
            {"count": 5, "next": f"{url}?page=3", "results": [3, 4]},
            {"count": 5, "next": None, "results": [5]},
        ]
        responses = [build_response(json.dumps(page)) for page in pages]
        session = HawcSession("https://hawc.test")
        session._session = build_session(*responses)

        assert list(session.iter_pages(url, {"q": "a"})) == [[1, 2], [3, 4], [5]]
        assert [r.url for r in responses] == [f"{url}?q=a", f"{url}?page=2", f"{url}?page=3"]

    def test_iter_pages_empty(self, build_response, build_session):
        session = HawcSession("https://hawc.test")
        session._session = build_session(
            build_response(json.dumps({"count": 0, "next": None, "results": []}))
        )
        assert list(session.iter_pages("https://hawc.test/items/")) == [[]]
