import time

import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.eco import models

from ..test_utils import check_timespent


def design_data(eco_data, **kw):
    vocab = eco_data.vocab
    data = {
        "name": "example eco design",
        "design": vocab.design_type.id,
        "study_setting": vocab.setting.id,
        "countries": [eco_data.country.id],
        "states": [],
        "ecoregions": [vocab.ecoregion.id],
        "habitats": [vocab.habitat.id],
        "habitats_as_reported": "habitat here",
        "climates": [vocab.climate.id],
        "climates_as_reported": "climate here",
    }
    data.update(kw)
    return data


@pytest.mark.django_db
class TestHeatmaps:
    @pytest.mark.parametrize("name", ["eco:heatmap_study_design", "eco:heatmap_results"])
    def test_permissions(self, eco_data, eco_roles, name, make_client):
        url = reverse(name, args=(eco_data.assessment.id,))
        assert make_client().get(url).status_code == 403
        assert make_client(eco_roles.other).get(url).status_code == 403
        for user in (eco_roles.reviewer, eco_roles.team, eco_roles.pm):
            assert make_client(user).get(url).status_code == 200


@pytest.mark.django_db
class TestResultFilterList:
    def test_permissions(self, eco_data, eco_roles, make_client):
        url = reverse("eco:result_list", args=(eco_data.assessment.id,))
        assert make_client().get(url).status_code == 403
        assert make_client(eco_roles.other).get(url).status_code == 403

    def test_list(self, eco_data, eco_roles, make_client):
        url = reverse("eco:result_list", args=(eco_data.assessment.id,))
        resp = make_client(eco_roles.reviewer).get(url)
        assert resp.status_code == 200
        assert list(resp.context["object_list"]) == [eco_data.result]

        resp = make_client(eco_roles.reviewer).get(url, {"search": "no-match"})
        assert list(resp.context["object_list"]) == []

    def test_unpublished_hidden_from_reviewers(self, eco_data, eco_roles, make_client):
        eco_data.study.published = False
        eco_data.study.save()
        url = reverse("eco:result_list", args=(eco_data.assessment.id,))
        assert list(make_client(eco_roles.reviewer).get(url).context["object_list"]) == []
        assert len(make_client(eco_roles.team).get(url).context["object_list"]) == 1


@pytest.mark.django_db
class TestNestedTermList:
    def test_query(self, eco_terms, make_client):
        url = reverse("eco:term_list")
        client = make_client()

        resp = client.get(url)
        assert resp.status_code == 200
        assert len(resp.context["object_list"]) == 3

        resp = client.get(url, {"name__contains": "zzz"})
        assert resp.status_code == 200
        assert len(resp.context["object_list"]) == 0

        resp = client.get(url, {"name__contains": "Chi"})
        # matches include their ancestors
        assert [obj.name for obj in resp.context["object_list"]] == ["Parent", "Child"]


@pytest.mark.django_db
class TestDesignViews:
    def test_create(self, eco_data, eco_roles, make_client):
        url = reverse("eco:design_create", args=(eco_data.study.id,))
        client = make_client(eco_roles.team)
        assert client.get(url).status_code == 200

        n_designs = models.Design.objects.count()
        resp = client.post(url, data=design_data(eco_data), follow=True)
        assert resp.status_code == 200
        assert models.Design.objects.count() == n_designs + 1
        design = resp.context["object"]
        assert design.name == "example eco design"
        assert design.study == eco_data.study
        assert resp.redirect_chain[-1][0] == design.get_update_url()
        assert "eco/design_update.html" in [t.name for t in resp.templates]

    def test_create_invalid(self, eco_data, eco_roles, make_client):
        url = reverse("eco:design_create", args=(eco_data.study.id,))
        n_designs = models.Design.objects.count()
        resp = make_client(eco_roles.team).post(url, data={"name": "missing fields"})
        assert resp.status_code == 200
        assert models.Design.objects.count() == n_designs
        assert resp.context["form"].errors

    def test_update(self, eco_data, eco_roles, make_client):
        url = eco_data.design.get_update_url()
        client = make_client(eco_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assert list(resp.context["causes"]) == [eco_data.cause]
        assert list(resp.context["effects"]) == [eco_data.effect]
        assert list(resp.context["results"]) == [eco_data.result]

        resp = client.post(url, data=design_data(eco_data, name="renamed"), follow=True)
        assert resp.status_code == 200
        assert "eco/design_detail.html" in [t.name for t in resp.templates]
        eco_data.design.refresh_from_db()
        assert eco_data.design.name == "renamed"

    def test_detail(self, eco_data, eco_roles, make_client):
        resp = make_client(eco_roles.reviewer).get(eco_data.design.get_absolute_url())
        assert resp.status_code == 200
        assert list(resp.context["causes"]) == [eco_data.cause]
        assert list(resp.context["effects"]) == [eco_data.effect]
        assert list(resp.context["results"]) == [eco_data.result]

    def test_delete(self, eco_data, eco_roles, make_client):
        url = eco_data.design.get_delete_url()
        client = make_client(eco_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assert list(resp.context["results"]) == [eco_data.result]

        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == eco_data.study.get_absolute_url()
        assert not models.Design.objects.filter(id=eco_data.design.id).exists()

    def test_get_design_relations_scoped_to_design(self, eco_data, eco_roles, make_client):
        other = baker.make(
            "eco.Design",
            study=eco_data.study,
            design=eco_data.vocab.design_type,
            study_setting=eco_data.vocab.setting,
        )
        resp = make_client(eco_roles.pm).get(other.get_absolute_url())
        assert list(resp.context["results"]) == []


@pytest.mark.django_db
class TestTimeSpentEditing:
    def _valid_cause(self, eco_data):
        return {
            "cause-new-name": "Total N",
            "cause-new-term": eco_data.terms.child.id,
            "cause-new-level": "0.054-12.4",
            "cause-new-level_units": "mg/L",
            "cause-new-duration": "NA",
        }

    # check that time spent editing is captured for this app
    def test_design(self, eco_data, eco_roles, make_client):
        client = make_client(eco_roles.team)
        htmx_headers = {"hx-request": "true"}

        # DesignCreate
        url = reverse("eco:design_create", args=(eco_data.study.id,))
        client.get(url)
        time.sleep(0.05)
        resp = client.post(url, data=design_data(eco_data), follow=True)
        assert resp.status_code == 200
        design = resp.context["object"]
        seconds = check_timespent(design).seconds

        # DesignViewSet update
        url = reverse("eco:design-htmx", args=(design.id, "update"))
        client.get(url, headers=htmx_headers)
        time.sleep(0.05)
        resp = client.post(url, data=design_data(eco_data), headers=htmx_headers)
        assert resp.status_code == 200
        assert check_timespent(design).seconds > seconds

        # DesignChildViewSet create
        url = reverse("eco:cause-htmx", args=(design.id, "create"))
        client.get(url, headers=htmx_headers)
        time.sleep(0.05)
        resp = client.post(url, data=self._valid_cause(eco_data), headers=htmx_headers)
        assert resp.status_code == 200
        cause = resp.context["object"]
        seconds = check_timespent(cause).seconds

        # DesignChildViewSet update
        url = reverse("eco:cause-htmx", args=(cause.id, "update"))
        client.get(url, headers=htmx_headers)
        time.sleep(0.05)
        data = {k.replace("new", str(cause.id)): v for k, v in self._valid_cause(eco_data).items()}
        resp = client.post(url, data=data, headers=htmx_headers)
        assert resp.status_code == 200
        assert check_timespent(cause).seconds > seconds
