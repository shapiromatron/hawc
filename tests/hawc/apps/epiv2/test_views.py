import time

import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.epiv2 import models
from hawc.apps.mgmt.constants import TaskStatus, TaskType
from hawc.apps.mgmt.models import Task

from ..test_utils import check_timespent
from .data import design_form_data, form_data


@pytest.mark.django_db
class TestHeatmaps:
    @pytest.mark.parametrize("name", ["epiv2:heatmap-study-design", "epiv2:heatmap-result"])
    def test_permissions(self, epiv2_data, epiv2_roles, name, make_client):
        url = reverse(name, args=(epiv2_data.assessment.id,))
        assert make_client().get(url).status_code == 403
        assert make_client(epiv2_roles.other).get(url).status_code == 403
        for user in (epiv2_roles.reviewer, epiv2_roles.team, epiv2_roles.pm):
            assert make_client(user).get(url).status_code == 200

    @pytest.mark.parametrize(
        ("name", "data_class", "api_name"),
        [
            ("epiv2:heatmap-study-design", "epidemiology-v2-study-design", "study-export"),
            ("epiv2:heatmap-result", "epidemiology-v2-result-summary", "export"),
        ],
    )
    def test_config(self, epiv2_data, epiv2_roles, name, data_class, api_name, make_client):
        url = reverse(name, args=(epiv2_data.assessment.id,))
        resp = make_client(epiv2_roles.reviewer).get(url)
        data = resp.context["config"]["data"]
        api_url = reverse(f"epiv2:api:assessment-{api_name}", args=(epiv2_data.assessment.id,))
        assert data["data_class"] == data_class
        assert data["data_url"] == api_url
        # only editors can clear caches
        assert data["clear_cache_url"] is None

        resp = make_client(epiv2_roles.team).get(url, {"unpublished": "true"})
        data = resp.context["config"]["data"]
        assert data["data_url"] == api_url + "?unpublished=true"
        assert data["clear_cache_url"] is not None


@pytest.mark.django_db
class TestOutcomeView:
    def test_permissions(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:outcome", args=(epiv2_data.assessment.id,))
        assert make_client().get(url).status_code == 403
        assert make_client(epiv2_roles.other).get(url).status_code == 403

    def test_list(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:outcome", args=(epiv2_data.assessment.id,))
        resp = make_client(epiv2_roles.reviewer).get(url)
        assert resp.status_code == 200
        assert list(resp.context["object_list"]) == [epiv2_data.outcome]
        assert "Systolic" in resp.content.decode()

        resp = make_client(epiv2_roles.reviewer).get(url, {"name": "no-match"})
        assert list(resp.context["object_list"]) == []
        assert "No outcomes available" in resp.content.decode()

    def test_unpublished_hidden_from_reviewers(self, epiv2_data, epiv2_roles, make_client):
        epiv2_data.study.published = False
        epiv2_data.study.save()
        url = reverse("epiv2:outcome", args=(epiv2_data.assessment.id,))
        assert list(make_client(epiv2_roles.reviewer).get(url).context["object_list"]) == []
        assert len(make_client(epiv2_roles.team).get(url).context["object_list"]) == 1


@pytest.mark.django_db
class TestDesignViews:
    def test_create_get(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design_create", args=(epiv2_data.study.id,))
        resp = make_client(epiv2_roles.team).get(url)
        assert resp.status_code == 200
        assert resp.context["form"].instance.study == epiv2_data.study

    def test_create(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design_create", args=(epiv2_data.study.id,))
        client = make_client(epiv2_roles.team)

        n = models.Design.objects.count()
        resp = client.post(url, data=design_form_data(epiv2_data, summary="new"), follow=True)
        assert resp.status_code == 200
        assert models.Design.objects.count() == n + 1
        design = resp.context["object"]
        assert design.summary == "new"
        assert design.study == epiv2_data.study
        # redirected to the update page
        assert resp.redirect_chain[-1][0] == design.get_update_url()
        assert "epiv2/design_update.html" in [t.name for t in resp.templates]

    def test_create_invalid(self, epiv2_data, epiv2_roles, make_client):
        url = reverse("epiv2:design_create", args=(epiv2_data.study.id,))
        n = models.Design.objects.count()
        resp = make_client(epiv2_roles.team).post(url, data={"summary": "missing fields"})
        assert resp.status_code == 200
        assert models.Design.objects.count() == n
        assert resp.context["form"].errors

    def test_create_starts_extraction_task(self, epiv2_data, epiv2_roles, make_client):
        tasks = Task.objects.filter(study=epiv2_data.study)
        tasks.filter(type=TaskType.PREPARATION).update(status=TaskStatus.STARTED)
        tasks.filter(type=TaskType.EXTRACTION).update(status=TaskStatus.NOT_STARTED, owner=None)

        url = reverse("epiv2:design_create", args=(epiv2_data.study.id,))
        resp = make_client(epiv2_roles.team).post(url, data=design_form_data(epiv2_data))
        assert resp.status_code == 302
        prep = tasks.get(type=TaskType.PREPARATION)
        extraction = tasks.get(type=TaskType.EXTRACTION)
        assert prep.status == TaskStatus.COMPLETED
        assert extraction.status == TaskStatus.STARTED
        assert extraction.owner == epiv2_roles.team

    def test_update(self, epiv2_data, epiv2_roles, make_client):
        url = epiv2_data.design.get_update_url()
        client = make_client(epiv2_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assert "epiv2/design_update.html" in [t.name for t in resp.templates]
        for child in ("BPA", "Exposure 1", "Level 1", "Systolic", "Set A"):
            assert child in resp.content.decode()

        resp = client.post(url, data=design_form_data(epiv2_data, summary="renamed"), follow=True)
        assert resp.status_code == 200
        assert "epiv2/design_detail.html" in [t.name for t in resp.templates]
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "renamed"

    def test_update_invalid(self, epiv2_data, epiv2_roles, make_client):
        url = epiv2_data.design.get_update_url()
        resp = make_client(epiv2_roles.pm).post(url, data={"summary": ""})
        assert resp.status_code == 200
        assert resp.context["form"].errors
        epiv2_data.design.refresh_from_db()
        assert epiv2_data.design.summary == "Population 1"

    def test_detail(self, epiv2_data, epiv2_roles, make_client):
        resp = make_client(epiv2_roles.reviewer).get(epiv2_data.design.get_absolute_url())
        assert resp.status_code == 200
        assert resp.context["object"] == epiv2_data.design
        content = resp.content.decode()
        for text in ("Population 1", "BPA", "Exposure 1", "Level 1", "Systolic", "Set A"):
            assert text in content

    def test_delete(self, epiv2_data, epiv2_roles, make_client):
        url = epiv2_data.design.get_delete_url()
        client = make_client(epiv2_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assert "epiv2/design_confirm_delete.html" in [t.name for t in resp.templates]

        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == epiv2_data.study.get_absolute_url()
        assert not models.Design.objects.filter(id=epiv2_data.design.id).exists()
        assert not models.DataExtraction.objects.exists()

    def test_design_not_shared(self, epiv2_data, epiv2_roles, make_client):
        other = baker.make("epiv2.Design", study=epiv2_data.study, age_profile=[], summary="Other")
        resp = make_client(epiv2_roles.pm).get(other.get_absolute_url())
        content = resp.content.decode()
        assert "Other" in content
        assert "BPA" not in content
        assert "Systolic" not in content


@pytest.mark.django_db
class TestTimeSpentEditing:
    # check that time spent editing is captured for this app
    def test_design(self, epiv2_data, epiv2_roles, make_client):
        client = make_client(epiv2_roles.team)
        htmx_headers = {"hx-request": "true"}

        # DesignCreate
        url = reverse("epiv2:design_create", args=(epiv2_data.study.id,))
        client.get(url)
        time.sleep(0.05)
        resp = client.post(url, data=design_form_data(epiv2_data), follow=True)
        assert resp.status_code == 200
        design = resp.context["object"]
        seconds = check_timespent(design).seconds

        # DesignViewSet update
        url = reverse("epiv2:design-htmx", args=(design.id, "update"))
        client.get(url, headers=htmx_headers)
        time.sleep(0.05)
        resp = client.post(url, data=design_form_data(epiv2_data), headers=htmx_headers)
        assert resp.status_code == 200
        assert check_timespent(design).seconds > seconds

        # DesignChildViewSet create
        url = reverse("epiv2:chemical-htmx", args=(design.id, "create"))
        client.get(url, headers=htmx_headers)
        time.sleep(0.05)
        resp = client.post(
            url, data=form_data(epiv2_data, "chemical", dsstox=""), headers=htmx_headers
        )
        assert resp.status_code == 200
        chemical = resp.context["object"]
        seconds = check_timespent(chemical).seconds

        # DesignChildViewSet update
        url = reverse("epiv2:chemical-htmx", args=(chemical.id, "update"))
        client.get(url, headers=htmx_headers)
        time.sleep(0.05)
        data = form_data(epiv2_data, "chemical", prefix=chemical.id, dsstox="")
        resp = client.post(url, data=data, headers=htmx_headers)
        assert resp.status_code == 200
        assert check_timespent(chemical).seconds > seconds
