import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.db import connection
from django.test import TestCase
from playwright.sync_api import Page

RUN_INTEGRATION = os.environ.get("INTEGRATION_TESTS") is not None
if RUN_INTEGRATION:
    os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"


def run_committed(func: Callable[..., Any], *args, **kwargs) -> Any:
    """Run func in a new thread (and database connection), so its changes are committed.

    Test cases run inside a transaction which the live server cannot see; use this to create
    data needed by the browser. The data persists until the database is next reloaded (at the
    start of the test session).
    """

    def wrapper():
        try:
            return func(*args, **kwargs)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(wrapper).result()


def _database_marker(cls):
    if RUN_INTEGRATION:
        return pytest.mark.django_db(cls)
    return cls


@pytest.mark.skipif(not RUN_INTEGRATION, reason="integration test")
@_database_marker
class PlaywrightTestCase(StaticLiveServerTestCase, TestCase):
    """
    We use a single class that inherits from both StaticLiveServerTestCase and TestCase
    in order to supersede properties of StaticLiveServerTestCase that cause the database to be
    flushed after every test, while still being able to utilize a live server for HTTP requests.

    Further reading: https://code.djangoproject.com/ticket/23640#comment:3
    """

    host = os.environ.get("LIVESERVER_HOST", "localhost")
    port = int(os.environ.get("LIVESERVER_PORT", 0))

    @pytest.fixture(autouse=True)
    def set_page(self, page: Page):
        self.page: Page = page

    def login_and_goto_url(
        self, page: Page, url: str = "", username: str = "admin@hawcproject.org"
    ):
        """
        Login and go to the given url if one is given.

        Args:
            page (Page): login page
            url (str, optional): the URL to go to
            username (str, optional): User to login as; defaults to "admin@hawcproject.org"
        """

        page.locator('a.nav-link:has-text("Login")').click()
        page.locator('input[name="username"]').fill(username)
        page.locator('input[name="password"]').fill("pw")
        page.locator('input:has-text("Login")').click()
        if url:
            page.goto(url)
