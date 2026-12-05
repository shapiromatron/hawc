import pytest
from django.core.cache import cache
from django.urls import reverse
from model_bakery import baker

from hawc.apps.eco import models
from hawc.apps.eco.api import CACHE_KEY

JSON = "?format=json"


@pytest.fixture
def unpublished(eco_data):
    """An unpublished design/result in the same assessment as `eco_data`."""
    study = baker.make("study.Study", assessment=eco_data.assessment, eco=True, published=False)
    design = baker.make(
        "eco.Design",
        study=study,
        design=eco_data.vocab.design_type,
        study_setting=eco_data.vocab.setting,
    )
    cause = baker.make("eco.Cause", study=study, term=eco_data.terms.child)
    effect = baker.make("eco.Effect", study=study, term=eco_data.terms.other)
    return baker.make(
        "eco.Result",
        design=design,
        cause=cause,
        effect=effect,
        relationship_direction=0,
        statistical_sig_type=eco_data.vocab.sig_type,
    )


@pytest.mark.django_db
class TestAssessmentViewSet:
    @pytest.mark.parametrize(
        ("name", "key"),
        [("export", "result-name"), ("study-export", "short_citation")],
    )
    def test_exports(self, eco_data, eco_roles, unpublished, name, key, make_client):
        url = reverse(f"eco:api:assessment-{name}", args=(eco_data.assessment.id,)) + JSON

        # private assessment; non-members cannot view
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(eco_roles.other, api=True).get(url).status_code == 403

        # reviewers and team only see published content by default
        for user in (eco_roles.reviewer, eco_roles.team, eco_roles.pm):
            resp = make_client(user, api=True).get(url)
            assert resp.status_code == 200
            assert len(resp.json()) == 1

        # team members can request unpublished data
        for user in (eco_roles.team, eco_roles.pm):
            resp = make_client(user, api=True).get(url + "&unpublished=true")
            assert resp.status_code == 200
            assert len(resp.json()) == 2

        # reviewers cannot
        resp = make_client(eco_roles.reviewer, api=True).get(url + "&unpublished=true")
        assert resp.status_code == 403

    def test_export_content(self, eco_data, eco_roles, make_client):
        url = reverse("eco:api:assessment-export", args=(eco_data.assessment.id,)) + JSON
        (row,) = make_client(eco_roles.pm, api=True).get(url).json()
        assert row["result-name"] == "Result 1"
        assert row["cause-name"] == "Cause 1"
        assert row["design-countries"] == "United States"

    def test_study_export_content(self, eco_data, eco_roles, make_client):
        url = reverse("eco:api:assessment-study-export", args=(eco_data.assessment.id,)) + JSON
        (row,) = make_client(eco_roles.pm, api=True).get(url).json()
        assert row["study_id"] == eco_data.study.id
        assert row["designs"] == "Design 1"
        assert row["causes"] == "Cause 1"

    def test_study_export_excludes_non_eco_studies(self, eco_data, eco_roles, make_client):
        baker.make("study.Study", assessment=eco_data.assessment, eco=False, published=True)
        url = reverse("eco:api:assessment-study-export", args=(eco_data.assessment.id,)) + JSON
        assert len(make_client(eco_roles.pm, api=True).get(url).json()) == 1


@pytest.mark.django_db
class TestTermViewSet:
    @pytest.fixture(autouse=True)
    def clear_cache(self):
        cache.delete(CACHE_KEY)
        yield
        cache.delete(CACHE_KEY)

    def test_nested(self, eco_terms, eco_roles, make_client):
        url = reverse("eco:api:terms-nested") + JSON

        # must be authenticated
        assert make_client(api=True).get(url).status_code == 403

        resp = make_client(eco_roles.other, api=True).get(url)
        assert resp.status_code == 200
        assert [(row["Depth"], row["Level 1"], row["Level 2"]) for row in resp.json()] == [
            (1, "Other", "-"),
            (1, "Parent", "-"),
            (2, "Parent", "Child"),
        ]

    def test_cached_until_flushed(self, eco_terms, eco_roles, make_client):
        url = reverse("eco:api:terms-nested") + JSON
        client = make_client(eco_roles.other, api=True)
        assert len(client.get(url).json()) == 3

        models.NestedTerm.add_root(name="Added")
        assert len(client.get(url).json()) == 3  # cached
        assert len(client.get(url + "&flush").json()) == 4


@pytest.mark.django_db
class TestCleanupViewSets:
    @pytest.mark.parametrize(
        ("basename", "attr", "model"),
        [
            ("design", "design", models.Design),
            ("cause", "cause", models.Cause),
            ("effect", "effect", models.Effect),
            ("result", "result", models.Result),
        ],
    )
    def test_list_and_fields(self, eco_data, eco_roles, basename, attr, model, make_client):
        item = getattr(eco_data, attr)
        list_url = reverse(f"eco:api:{basename}-cleanup-list")
        query = f"?assessment_id={eco_data.assessment.id}"

        # team members or higher only
        assert make_client(api=True).get(list_url + query).status_code == 403
        assert make_client(eco_roles.reviewer, api=True).get(list_url + query).status_code == 403

        resp = make_client(eco_roles.team, api=True).get(list_url + query)
        assert resp.status_code == 200
        (row,) = resp.json()
        assert row["id"] == item.id
        assert row["study_short_citation"] == "Foo et al. 2020"

        # other assessments are not included
        other = baker.make("assessment.Assessment")
        client = make_client(eco_roles.admin, api=True)
        assert client.get(f"{list_url}?assessment_id={other.id}").json() == []

        resp = make_client(eco_roles.team, api=True).get(
            reverse(f"eco:api:{basename}-cleanup-fields") + query
        )
        assert resp.status_code == 200
        assert resp.json()["text_cleanup_fields"] == list(model.TEXT_CLEANUP_FIELDS)

    @pytest.mark.parametrize(
        ("basename", "attr", "field"),
        [
            ("design", "design", "name"),
            ("cause", "cause", "name"),
            ("effect", "effect", "name"),
            ("result", "result", "name"),
        ],
    )
    def test_bulk_update(self, eco_data, eco_roles, basename, attr, field, make_client):
        item = getattr(eco_data, attr)
        url = reverse(f"eco:api:{basename}-cleanup-list")
        url += f"?assessment_id={eco_data.assessment.id}&ids={item.id}"
        client = make_client(eco_roles.team, api=True)
        resp = client.patch(
            url,
            {field: "updated"},
            format="json",
            headers={"X-CUSTOM-BULK-OPERATION": "1"},
        )
        assert resp.status_code == 204
        item.refresh_from_db()
        assert getattr(item, field) == "updated"
