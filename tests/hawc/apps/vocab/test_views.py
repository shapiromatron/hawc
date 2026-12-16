import json

import pytest
from django.urls import reverse
from pytest_django.asserts import assertTemplateUsed


@pytest.mark.django_db
class TestVocabBrowse:
    @pytest.mark.parametrize(
        ("name", "template", "crumb"),
        [
            ("ehv", "vocab/ehv_browse.html", "Environmental Health Vocabulary"),
            ("toxrefdb", "vocab/toxrefdb_browse.html", "ToxRefDB Vocabulary"),
        ],
    )
    def test_get(self, ehv, toxrefdb, users, make_client, name, template, crumb):
        # public; anonymous users may browse
        for user in (None, users.user):
            resp = make_client(user).get(reverse(f"vocab:{name}-browse"))
            assert resp.status_code == 200
            assertTemplateUsed(resp, template)
            assert resp.context["breadcrumbs"][-1].name == crumb

    @pytest.mark.parametrize(
        ("name", "term"), [("ehv", "Fatty Acid Balance"), ("toxrefdb", "dysplasia")]
    )
    def test_config(self, ehv, toxrefdb, make_client, name, term):
        resp = make_client().get(reverse(f"vocab:{name}-browse"))
        config = json.loads(resp.context["config"])
        assert config["app"] == "animalStartup"
        assert config["page"] == "vocabBrowserStartup"
        assert config["data"]["vocab"] == name
        csv = config["data"]["data"]
        assert csv.splitlines()[0].endswith("name_term_id,name")
        assert term in csv

    def test_config_is_cached(self, ehv, make_client):
        url = reverse("vocab:ehv-browse")
        first = make_client().get(url).context["config"]
        ehv.system.name = "Changed"
        ehv.system.save()
        assert make_client().get(url).context["config"] == first

    def test_empty(self, db, make_client):
        resp = make_client().get(reverse("vocab:ehv-browse"))
        assert resp.status_code == 200
