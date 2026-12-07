import re

from model_bakery import baker
from playwright.sync_api import expect

from hawc.apps.eco import constants, models
from hawc.apps.epi.models import Country

from .common import PlaywrightTestCase, run_committed


def create_eco_data() -> int:
    """Create an eco design with a cause, effect, and result on the fixture study.

    The database is flushed and reloaded at the start of each test session, so no cleanup needed.
    """
    V = constants.VocabCategories
    vocab = lambda category, value: baker.make(  # noqa: E731
        "eco.Vocab", category=category, value=value
    )
    term = models.NestedTerm.add_root(name="term")
    bio_org = vocab(V.BIO_ORG, "Ecosystem")
    design = baker.make(
        "eco.Design",
        study_id=1,
        name="example eco design",
        design=vocab(V.TYPE, "Observational/gradient"),
        study_setting=vocab(V.SETTING, "Field"),
        countries=[Country.objects.first()],
        habitats=[vocab(V.HABITAT, "Terrestrial")],
        climates=[vocab(V.CLIMATE, "Temperate")],
    )
    cause = baker.make(
        "eco.Cause", study_id=1, name="cause", term=term, biological_organization=bio_org
    )
    effect = baker.make(
        "eco.Effect", study_id=1, name="effect", term=term, biological_organization=bio_org
    )
    baker.make(
        "eco.Result",
        design=design,
        cause=cause,
        effect=effect,
        relationship_direction=constants.ChangeTrajectory.INCREASE,
        modifying_factors="one",
        variability=vocab(V.RESPONSE_VARIABILITY, "95% CI"),
        statistical_sig_type=vocab(V.STATISTICAL, "P-value"),
    )
    return design.id


class TestEco(PlaywrightTestCase):
    def test_eco(self):
        page = self.page
        design_id = run_committed(create_eco_data)
        page.goto(self.live_server_url)

        # /eco/design/:id/
        self.login_and_goto_url(
            page, f"{self.live_server_url}/eco/design/{design_id}/", "pm@hawcproject.org"
        )

        # Check that all tables are visible on detail page
        expect(page.locator("text=Causes")).to_be_visible()
        expect(page.locator("text=Effects")).to_be_visible()
        expect(page.locator("text=Results")).to_be_visible()

        # Go to Update page
        page.locator("text=Actions").click()
        page.locator('a:has-text("Update")').click()

        # JS (htmx) must be initialized before interacting with the page
        page.wait_for_load_state("networkidle")

        # Update study design
        with page.expect_response(re.compile(r"/eco/designv2/\d+/update/")) as resp:
            page.locator("#design-update").click(delay=100)
        assert resp.value.ok is True
        page.locator('textarea[name="habitats_as_reported"]').click()
        page.locator('textarea[name="habitats_as_reported"]').fill("habitat update")
        page.locator("text=Save").click()

        # Create new Cause
        with page.expect_response(re.compile(r"/eco/cause/\d+/create/")) as resp:
            page.locator("#cause-create").click()
        assert resp.value.ok is True
        page.locator('.form-cause input[name="cause-new-name"]').fill("new cause")
        page.locator('select[name="cause-new-term"]+span.select2-container').click()
        page.locator('input[role="searchbox"]').type("term")
        page.locator('li[role="option"]:has-text("term")').click()
        page.get_by_label("Level*").fill("test!")
        page.locator('select[name="cause-new-duration"]+span.select2-container').click()
        page.locator('input[role="searchbox"]').fill("3 days")
        # buggy?
        page.locator("#cause-save").focus()
        page.locator("#cause-save").click(delay=100)
        page.locator("#cause-save").click(delay=100)
        # clone cause
        with page.expect_response(re.compile(r"/eco/cause/\d+/clone/")) as resp:
            page.locator("#cause-clone").nth(1).click(delay=100)
        assert resp.value.ok is True
        # Delete new cause
        page.locator("#cause-delete").nth(2).click()
        page.locator("#cause-confirm-del").click()

        # Create effect
        with page.expect_response(re.compile(r"/eco/effect/\d+/create/")) as resp:
            page.locator("#effect-create").click()
        assert resp.value.ok is True
        page.locator('.form-effect input[name="effect-new-name"]').fill("new effect")
        page.locator('select[name="effect-new-term"]+span.select2-container').click()
        page.locator('input[role="searchbox"]').type("term")
        page.locator('li[role="option"]:has-text("term")').click()
        page.locator('select[name="effect-new-units"]+span.select2-container').click()
        page.locator('input[role="searchbox"]').fill("grams")
        page.locator("#effect-save").click()
        # clone effect
        with page.expect_response(re.compile(r"/eco/effect/\d+/clone/")) as resp:
            page.locator("#effect-clone").nth(1).click(delay=100)
        assert resp.value.ok is True
        # Delete copied effect
        page.locator("#effect-delete").nth(2).click()
        page.locator("#effect-confirm-del").click()

        # Create result
        with page.expect_response(re.compile(r"/eco/result/\d+/create/")) as resp:
            page.locator("#result-create").click()
        assert resp.value.ok is True
        page.locator('.form-result input[name="result-new-name"]').fill("name!")
        page.locator('select[name="result-new-cause"]').select_option(index=2)
        page.locator('select[name="result-new-effect"]').select_option(index=2)
        page.locator('select[name="result-new-relationship_direction"]').select_option("0")
        page.locator('input[name="result-new-modifying_factors"]').click()
        page.locator('input[name="result-new-modifying_factors"]').fill("none")
        page.locator('select[name="result-new-variability"]').select_option(label="95% CI")
        page.locator('select[name="result-new-statistical_sig_type"]').select_option(
            label="P-value"
        )
        page.locator("#result-save").click()
        expect(page.locator('span:has-text("none")')).to_be_visible()
        # clone result
        with page.expect_response(re.compile(r"/eco/result/\d+/clone/")) as resp:
            page.locator("#result-clone").nth(1).click(delay=100)
        assert resp.value.ok is True
        # Delete copy
        page.locator("#result-delete").nth(2).click()
        page.locator("#result-confirm-del").click()

        # Expect page changes
        page.locator("#design-page-cancel").click()
        expect(page.locator("text=habitat update")).to_be_visible()
        expect(page.locator("text=new cause").nth(1)).to_be_visible()
        expect(page.locator("text=new effect").nth(1)).to_be_visible()
        expect(page.locator('span:has-text("none")')).to_be_visible()
        expect(page.locator("#result-tbody > tr")).to_have_count(2)
        expect(page.locator("#cause-tbody > tr")).to_have_count(2)
        expect(page.locator("#effect-tbody > tr")).to_have_count(2)
