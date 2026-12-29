import json
import re
from pathlib import Path

from playwright.sync_api import expect

from hawc.apps.bmd.models import Session

from .common import PlaywrightTestCase, run_committed

LEGACY_SESSION = Path(__file__).parents[1] / "data/bmd/bmds2-session.json"


def create_bmds2_session() -> int:
    """Create a legacy (BMDS 2) session with real outputs on a fixture dichotomous endpoint."""
    return Session.objects.create(
        endpoint_id=8, dose_units_id=1, active=True, **json.loads(LEGACY_SESSION.read_text())
    ).id


class TestBmd(PlaywrightTestCase):
    def test_bmds2_view(self):
        # confirm that page renders
        page = self.page
        session_id = run_committed(create_bmds2_session)
        page.goto(self.live_server_url)

        self.login_and_goto_url(
            page, f"{self.live_server_url}/bmd/session/{session_id}/", "team@hawcproject.org"
        )
        page.get_by_role("tab", name="BMD setup").click()
        expect(page.get_by_role("heading", name="Selected models and options")).to_be_visible()

        page.get_by_role("tab", name="Results").click()
        expect(page.get_by_role("heading", name="BMDS output summary")).to_be_visible()

        page.get_by_role("tab", name="Model recommendation and").click()
        expect(page.get_by_role("columnheader", name="Recommendation")).to_be_visible()

    def test_dichotomous_execution(self):
        page = self.page
        page.goto(self.live_server_url)

        # go to bmd list for an endpoint
        self.login_and_goto_url(
            page, f"{self.live_server_url}/bmd/endpoint/12/", "team@hawcproject.org"
        )
        page.get_by_text("Actions").click()
        page.get_by_role("link", name="Create new").click()

        # execute an analysis
        page.get_by_role("button", name=re.compile("Execute Analysis")).click()
        expect(page.get_by_test_id("executing-spinner")).to_be_visible()  # todo - extend timeout?

        # click a modal
        page.get_by_role("button", name="Hill").click()
        expect(page.get_by_role("columnheader", name="Parameter Settings")).to_be_visible()
        page.get_by_label("Close").click()

        # select a model
        page.get_by_role("combobox").select_option("0")
        page.get_by_label("Selection notes").click()
        page.get_by_label("Selection notes").fill("selected")
        page.get_by_role("button", name="Save model selection").click()
        expect(page.get_by_test_id("select-model-confirmation")).to_be_visible()

    def test_continuous_execution(self):
        page = self.page
        page.goto(self.live_server_url)

        # go to bmd list for an endpoint
        self.login_and_goto_url(
            page, f"{self.live_server_url}/bmd/endpoint/13/", "team@hawcproject.org"
        )
        page.get_by_text("Actions").click()
        page.get_by_role("link", name="Create new").click()

        # execute an analysis
        page.get_by_role("button", name=re.compile("Execute Analysis")).click()
        expect(page.get_by_test_id("executing-spinner")).to_be_visible()  # todo - extend timeout?

        # click a modal
        page.get_by_role("button", name="Hill").click()
        expect(page.get_by_role("columnheader", name="Parameter Settings")).to_be_visible()
        page.get_by_label("Close").click()

        # select a model
        page.get_by_role("combobox").select_option("0")
        page.get_by_label("Selection notes").click()
        page.get_by_label("Selection notes").fill("selected")
        page.get_by_role("button", name="Save model selection").click()
        expect(page.get_by_test_id("select-model-confirmation")).to_be_visible()
