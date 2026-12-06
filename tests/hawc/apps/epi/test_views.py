import time

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker
from pytest_django.asserts import assertTemplateUsed

from hawc.apps.assessment.models import Log
from hawc.apps.epi import constants, models
from hawc.apps.mgmt.constants import TaskStatus, TaskType
from hawc.apps.mgmt.models import Task

from ..test_utils import check_timespent
from . import views_data as fd


def template_names(resp) -> list[str]:
    return [t.name for t in resp.templates]


def last_log(obj):
    return Log.objects.filter(
        content_type=ContentType.objects.get_for_model(obj), object_id=obj.id
    ).latest("id")


@pytest.fixture
def outcome_set(epi_data):
    """A comparison set (with two groups) attached to the outcome instead of the population."""
    cs = baker.make(
        "epi.ComparisonSet",
        study_population=None,
        outcome=epi_data.outcome,
        name="Outcome set",
        exposure=epi_data.exposure,
        description="",
    )
    groups = [
        baker.make("epi.Group", comparison_set=cs, group_id=i, name=f"OG{i}", sex="B")
        for i in range(2)
    ]
    return cs, groups


@pytest.mark.django_db
class TestHeatmaps:
    @pytest.mark.parametrize(
        ("name", "data_class", "api_name"),
        [
            ("epi:heatmap_study_design", "epidemiology-study-design", "study-heatmap"),
            ("epi:heatmap_results", "epidemiology-result-summary", "result-heatmap"),
        ],
    )
    def test_config(self, epi_data, epi_roles, name, data_class, api_name, make_client):
        url = reverse(name, args=(epi_data.assessment.id,))
        resp = make_client(epi_roles.reviewer).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/heatmap.html")
        data = resp.context["config"]["data"]
        api_url = reverse(f"epi:api:assessment-{api_name}", args=(epi_data.assessment.id,))
        assert data["data_class"] == data_class
        assert data["data_url"] == api_url
        # only editors can clear caches
        assert data["clear_cache_url"] is None

        resp = make_client(epi_roles.team).get(url, {"unpublished": "true"})
        data = resp.context["config"]["data"]
        assert data["data_url"] == api_url + "?unpublished=true"
        assert data["clear_cache_url"] is not None


@pytest.mark.django_db
class TestCriteriaCreate:
    def test_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:studycriteria_create", args=(epi_data.assessment.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/criteria_form.html")
        assert resp.context["assessment"] == epi_data.assessment
        assert resp.context["form"].instance.assessment == epi_data.assessment

    def test_create(self, epi_data, epi_roles, make_client):
        url = reverse("epi:studycriteria_create", args=(epi_data.assessment.id,))
        resp = make_client(epi_roles.team).post(url, fd.criteria_data(description="Age > 18"))
        assert resp.status_code == 302
        assert resp.url == reverse("assessment:close_window")
        obj = models.Criteria.objects.get(assessment=epi_data.assessment, description="Age > 18")
        assert last_log(obj).message.startswith("Created")

    def test_invalid(self, epi_data, epi_roles, make_client):
        url = reverse("epi:studycriteria_create", args=(epi_data.assessment.id,))
        client = make_client(epi_roles.team)
        n = models.Criteria.objects.filter(assessment=epi_data.assessment).count()

        resp = client.post(url, fd.criteria_data(description=""))
        assert resp.status_code == 200
        assert "description" in resp.context["form"].errors

        # descriptions are unique in an assessment
        resp = client.post(url, fd.criteria_data(description=epi_data.inclusion.description))
        assert resp.status_code == 200
        assert "description" in resp.context["form"].errors
        count = models.Criteria.objects.filter(assessment=epi_data.assessment).count()
        assert count == n


@pytest.mark.django_db
class TestAdjustmentFactorCreate:
    def test_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:adjustmentfactor_create", args=(epi_data.assessment.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/adjustmentfactor_form.html")
        assert resp.context["form"].instance.assessment == epi_data.assessment

    def test_create(self, epi_data, epi_roles, make_client):
        url = reverse("epi:adjustmentfactor_create", args=(epi_data.assessment.id,))
        resp = make_client(epi_roles.team).post(url, fd.adjustment_factor_data())
        assert resp.status_code == 302
        assert resp.url == reverse("assessment:close_window")
        assert models.AdjustmentFactor.objects.filter(
            assessment=epi_data.assessment, description="New factor"
        ).exists()

    def test_invalid(self, epi_data, epi_roles, make_client):
        url = reverse("epi:adjustmentfactor_create", args=(epi_data.assessment.id,))
        client = make_client(epi_roles.team)
        data = fd.adjustment_factor_data(description=epi_data.adjustment_factor.description)
        resp = client.post(url, data)
        assert resp.status_code == 200
        assert "description" in resp.context["form"].errors
        assert models.AdjustmentFactor.objects.filter(assessment=epi_data.assessment).count() == 1


@pytest.mark.django_db
class TestStudyPopulation:
    def test_create_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:sp_create", args=(epi_data.study.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/studypopulation_form.html")
        assert resp.context["study"] == epi_data.study
        assert resp.context["form"].instance.study == epi_data.study

    def test_create_get_initial(self, epi_data, epi_roles, make_client):
        # a template study population copies its M2M criteria into the initial data
        url = reverse("epi:sp_create", args=(epi_data.study.id,))
        resp = make_client(epi_roles.team).get(url, {"initial": epi_data.study_population.id})
        assert resp.status_code == 200
        initial = resp.context["form"].initial
        assert initial["name"] == "Population 1"
        assert list(initial["inclusion_criteria"]) == [epi_data.inclusion.id]
        assert list(initial["exclusion_criteria"]) == [epi_data.exclusion.id]
        assert list(initial["confounding_criteria"]) == [epi_data.confounding.id]

    def test_create_initial_not_visible(self, epi_data, epi_roles, make_client):
        # templates from assessments the user cannot view are ignored
        hidden = baker.make("epi.StudyPopulation", name="Hidden", study__epi=True)
        url = reverse("epi:sp_create", args=(epi_data.study.id,))
        resp = make_client(epi_roles.team).get(url, {"initial": hidden.id})
        assert resp.status_code == 200
        assert resp.context["form"].initial.get("name") != "Hidden"

    def test_create(self, epi_data, epi_roles, make_client):
        url = reverse("epi:sp_create", args=(epi_data.study.id,))
        resp = make_client(epi_roles.team).post(
            url, fd.study_population_data(epi_data), follow=True
        )
        assert resp.status_code == 200
        obj = resp.context["object"]
        assert obj.name == "New population"
        assert obj.study == epi_data.study
        assert resp.redirect_chain[-1][0] == obj.get_absolute_url()
        assertTemplateUsed(resp, "epi/studypopulation_detail.html")
        assert list(obj.countries.all()) == [epi_data.country]
        assert list(obj.inclusion_criteria) == [epi_data.inclusion]
        assert list(obj.exclusion_criteria) == [epi_data.exclusion]
        assert list(obj.confounding_criteria) == [epi_data.confounding]
        assert last_log(obj).message.startswith("Created")

    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"name": ""}, "name"),
            ({"design": "XX"}, "design"),
            ({"countries": []}, "countries"),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, make_client, overrides, field):
        url = reverse("epi:sp_create", args=(epi_data.study.id,))
        n = epi_data.study.study_populations.count()
        data = fd.study_population_data(epi_data, **overrides)
        resp = make_client(epi_roles.team).post(url, data)
        assert resp.status_code == 200
        assert field in resp.context["form"].errors
        assert epi_data.study.study_populations.count() == n

    def test_create_starts_extraction_task(self, epi_data, epi_roles, make_client):
        tasks = Task.objects.filter(study=epi_data.study)
        tasks.filter(type=TaskType.PREPARATION).update(status=TaskStatus.STARTED)
        tasks.filter(type=TaskType.EXTRACTION).update(status=TaskStatus.NOT_STARTED, owner=None)

        url = reverse("epi:sp_create", args=(epi_data.study.id,))
        resp = make_client(epi_roles.team).post(url, fd.study_population_data(epi_data))
        assert resp.status_code == 302
        prep = tasks.get(type=TaskType.PREPARATION)
        extraction = tasks.get(type=TaskType.EXTRACTION)
        assert prep.status == TaskStatus.COMPLETED
        assert extraction.status == TaskStatus.STARTED
        assert extraction.owner == epi_roles.team

    def test_update(self, epi_data, epi_roles, make_client):
        sp = epi_data.study_population
        url = reverse("epi:sp_update", args=(sp.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/studypopulation_form.html")
        assert resp.context["object"] == sp
        assert list(resp.context["form"].fields["inclusion_criteria"].initial) == [
            epi_data.inclusion
        ]

        data = fd.study_population_data(
            epi_data, name="Renamed", inclusion_criteria=[], confounding_criteria=[]
        )
        resp = client.post(url, data, follow=True)
        assert resp.status_code == 200
        assert resp.redirect_chain[-1][0] == sp.get_absolute_url()
        sp.refresh_from_db()
        assert sp.name == "Renamed"
        assert list(sp.inclusion_criteria) == []
        assert list(sp.confounding_criteria) == []
        assert list(sp.exclusion_criteria) == [epi_data.exclusion]
        assert last_log(sp).message.startswith("Updated")

    def test_update_invalid(self, epi_data, epi_roles, make_client):
        sp = epi_data.study_population
        url = reverse("epi:sp_update", args=(sp.id,))
        resp = make_client(epi_roles.pm).post(url, fd.study_population_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors
        sp.refresh_from_db()
        assert sp.name == "Population 1"

    def test_delete(self, epi_data, epi_roles, make_client):
        sp = epi_data.study_population
        url = reverse("epi:sp_delete", args=(sp.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/studypopulation_confirm_delete.html")
        assert resp.context["cancel_url"] == sp.get_absolute_url()

        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == epi_data.study.get_absolute_url()
        assert not models.StudyPopulation.objects.filter(id=sp.id).exists()
        assert not models.Outcome.objects.filter(id=epi_data.outcome.id).exists()
        assert not models.Result.objects.filter(id=epi_data.result.id).exists()


@pytest.mark.django_db
class TestCopySelectors:
    @staticmethod
    def cases(d, outcome_set):
        cs, _ = outcome_set
        return {
            "sp": ("epi:sp_copy", d.study, d.study_population, "epi:sp_create"),
            "exp": ("epi:exp_copy", d.study_population, d.exposure, "epi:exp_create"),
            "outcome": ("epi:outcome_copy", d.study_population, d.outcome, "epi:outcome_create"),
            "result": ("epi:result_copy", d.outcome, d.result, "epi:result_create"),
            "cs_sp": ("epi:cs_copy", d.study_population, d.comparison_set, "epi:cs_create"),
            "cs_outcome": ("epi:cs_outcome_copy", d.outcome, cs, "epi:cs_outcome_create"),
        }

    @pytest.mark.parametrize("key", ["sp", "exp", "outcome", "result", "cs_sp", "cs_outcome"])
    def test_copy(self, epi_data, epi_roles, outcome_set, make_client, key):
        name, parent, selected, create_name = self.cases(epi_data, outcome_set)[key]
        url = reverse(name, args=(parent.id,))
        client = make_client(epi_roles.team)

        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "common/copy_selector.html")
        assert list(resp.context["form"].fields["selector"].queryset) == [selected]

        resp = client.post(url, {"selector": selected.id})
        assert resp.status_code == 302
        assert resp.url == reverse(create_name, args=(parent.id,)) + f"?initial={selected.id}"

    @pytest.mark.parametrize("key", ["sp", "exp", "outcome", "result", "cs_sp", "cs_outcome"])
    def test_copy_invalid(self, epi_data, epi_roles, outcome_set, make_client, key):
        name, parent, selected, _ = self.cases(epi_data, outcome_set)[key]
        other = build_other(selected)
        client = make_client(epi_roles.team)
        for selector in ("", other.id):
            resp = client.post(reverse(name, args=(parent.id,)), {"selector": selector})
            assert resp.status_code == 200
            assert "selector" in resp.context["form"].errors


def build_other(selected):
    """An object of the same type as the selected object, with a different parent."""
    study = baker.make("study.Study", epi=True)
    sp = baker.make("epi.StudyPopulation", study=study, countries=[])
    outcome = baker.make("epi.Outcome", assessment=study.assessment, study_population=sp)
    cs = baker.make("epi.ComparisonSet", study_population=sp, outcome=None)
    return {
        models.StudyPopulation: sp,
        models.Exposure: baker.make("epi.Exposure", study_population=sp),
        models.Outcome: outcome,
        models.Result: baker.make("epi.Result", outcome=outcome, comparison_set=cs),
        models.ComparisonSet: cs,
    }[type(selected)]


@pytest.mark.django_db
class TestExposure:
    def test_create_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:exp_create", args=(epi_data.study_population.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/exposure_form.html")
        assert resp.context["study_population"] == epi_data.study_population
        assert resp.context["form"].instance.study_population == epi_data.study_population
        assert len(resp.context["formset"].forms) == 1

    def test_create(self, epi_data, epi_roles, make_client):
        url = reverse("epi:exp_create", args=(epi_data.study_population.id,))
        data = fd.exposure_data(epi_data, rows=[fd.central_tendency_row(estimate="4.5")])
        resp = make_client(epi_roles.team).post(url, data, follow=True)
        assert resp.status_code == 200
        obj = resp.context["object"]
        assert obj.name == "New exposure"
        assert obj.study_population == epi_data.study_population
        assert resp.redirect_chain[-1][0] == obj.get_absolute_url()
        assertTemplateUsed(resp, "epi/exposure_detail.html")
        assert list(obj.central_tendencies.values_list("estimate", flat=True)) == [4.5]
        assert last_log(obj).message.startswith("Created")

    def test_create_get_initial(self, epi_data, epi_roles, make_client):
        url = reverse("epi:exp_create", args=(epi_data.study_population.id,))
        resp = make_client(epi_roles.team).get(url, {"initial": epi_data.exposure.id})
        assert resp.status_code == 200
        assert resp.context["form"].initial["name"] == "Exposure 1"

    def test_create_blank_extra_central_tendency(self, epi_data, epi_roles, make_client):
        # unchanged extra rows are saved with the new exposure
        url = reverse("epi:exp_create", args=(epi_data.study_population.id,))
        blank = fd.central_tendency_row(estimate="", estimate_type=constants.EstimateType.NONE)
        rows = [fd.central_tendency_row(estimate="4.5"), blank]
        resp = make_client(epi_roles.team).post(url, fd.exposure_data(epi_data, rows=rows))
        assert resp.status_code == 302
        exposure = models.Exposure.objects.get(name="New exposure")
        assert exposure.central_tendencies.count() == 2

    def test_create_invalid(self, epi_data, epi_roles, make_client):
        url = reverse("epi:exp_create", args=(epi_data.study_population.id,))
        client = make_client(epi_roles.team)
        n = models.Exposure.objects.filter(study_population=epi_data.study_population).count()

        # invalid form
        resp = client.post(url, fd.exposure_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors

        # at least one central tendency is required
        blank = fd.central_tendency_row(estimate="", estimate_type="")
        resp = client.post(url, fd.exposure_data(epi_data, rows=[blank]))
        assert resp.status_code == 200
        assert resp.context["formset"].non_form_errors()

        count = models.Exposure.objects.filter(study_population=epi_data.study_population).count()
        assert count == n

    def test_update_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:exp_update", args=(epi_data.exposure.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/exposure_form.html")
        assert len(resp.context["formset"].forms) == 1

        # an extra blank form is shown if there are no central tendencies
        epi_data.central_tendency.delete()
        resp = client.get(url)
        assert len(resp.context["formset"].forms) == 1
        assert not resp.context["formset"].forms[0].instance.pk

    def test_update(self, epi_data, epi_roles, make_client):
        exposure = epi_data.exposure
        ct = epi_data.central_tendency
        url = reverse("epi:exp_update", args=(exposure.id,))
        unchanged = fd.central_tendency_row(
            id=ct.id,
            estimate="1.5",
            estimate_type=constants.EstimateType.MEAN,
            variance="0.2",
            variance_type=constants.VarianceType.SD,
            lower_ci="1.0",
            upper_ci="2.0",
        )
        new = fd.central_tendency_row(estimate="9")
        data = fd.exposure_data(epi_data, rows=[unchanged, new], initial=1, name="Renamed")
        resp = make_client(epi_roles.pm).post(url, data, follow=True)
        assert resp.status_code == 200
        assert resp.redirect_chain[-1][0] == exposure.get_absolute_url()
        exposure.refresh_from_db()
        assert exposure.name == "Renamed"
        estimates = sorted(exposure.central_tendencies.values_list("estimate", flat=True))
        assert estimates == [1.5, 9.0]
        assert last_log(exposure).message.startswith("Updated")

    def test_update_delete_central_tendency(self, epi_data, epi_roles, make_client):
        exposure = epi_data.exposure
        ct = epi_data.central_tendency
        url = reverse("epi:exp_update", args=(exposure.id,))
        deleted = fd.central_tendency_row(id=ct.id, estimate="1.5", DELETE="on")
        new = fd.central_tendency_row(estimate="3")
        data = fd.exposure_data(epi_data, rows=[deleted, new], initial=1)
        resp = make_client(epi_roles.pm).post(url, data)
        assert resp.status_code == 302
        assert list(exposure.central_tendencies.values_list("estimate", flat=True)) == [3.0]

    def test_update_invalid(self, epi_data, epi_roles, make_client):
        exposure = epi_data.exposure
        url = reverse("epi:exp_update", args=(exposure.id,))
        resp = make_client(epi_roles.pm).post(url, fd.exposure_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors
        exposure.refresh_from_db()
        assert exposure.name == "Exposure 1"

    def test_delete(self, epi_data, epi_roles, make_client):
        exposure = epi_data.exposure
        url = reverse("epi:exp_delete", args=(exposure.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/exposure_confirm_delete.html")

        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == epi_data.study_population.get_absolute_url()
        assert not models.Exposure.objects.filter(id=exposure.id).exists()
        assert not models.CentralTendency.objects.filter(id=epi_data.central_tendency.id).exists()


@pytest.mark.django_db
class TestOutcomeFilterList:
    def test_list(self, epi_data, epi_roles, make_client):
        url = reverse("epi:outcome_list", args=(epi_data.assessment.id,))
        resp = make_client(epi_roles.reviewer).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/outcome_list.html")
        assert resp.context["assessment"] == epi_data.assessment
        assert list(resp.context["object_list"]) == [epi_data.outcome]
        assert "Outcome 1" in resp.content.decode()

        resp = make_client(epi_roles.reviewer).get(url, {"name": "no-match"})
        assert list(resp.context["object_list"]) == []
        resp = make_client(epi_roles.reviewer).get(url, {"name": "outcome"})
        assert list(resp.context["object_list"]) == [epi_data.outcome]

    def test_unpublished_hidden_from_reviewers(self, epi_data, epi_roles, make_client):
        epi_data.study.published = False
        epi_data.study.save()
        url = reverse("epi:outcome_list", args=(epi_data.assessment.id,))
        assert list(make_client(epi_roles.reviewer).get(url).context["object_list"]) == []
        assert list(make_client(epi_roles.team).get(url).context["object_list"]) == [
            epi_data.outcome
        ]


@pytest.mark.django_db
class TestOutcome:
    def test_create_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:outcome_create", args=(epi_data.study_population.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/outcome_form.html")
        assert resp.context["study_population"] == epi_data.study_population
        form = resp.context["form"]
        assert form.instance.study_population == epi_data.study_population
        assert form.instance.assessment == epi_data.assessment

    def test_create(self, epi_data, epi_roles, make_client):
        url = reverse("epi:outcome_create", args=(epi_data.study_population.id,))
        resp = make_client(epi_roles.team).post(url, fd.outcome_data(epi_data), follow=True)
        assert resp.status_code == 200
        obj = resp.context["object"]
        assert obj.name == "New outcome"
        assert obj.study_population == epi_data.study_population
        assert obj.assessment == epi_data.assessment
        assert list(obj.effects.all()) == [epi_data.effect_tag]
        assert resp.redirect_chain[-1][0] == obj.get_absolute_url()
        assertTemplateUsed(resp, "epi/outcome_detail.html")
        assert last_log(obj).message.startswith("Created")

    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"name": ""}, "name"),
            ({"diagnostic": "99"}, "diagnostic"),
            ({"outcome_n": "-1"}, "outcome_n"),
        ],
    )
    def test_create_invalid(self, epi_data, epi_roles, make_client, overrides, field):
        url = reverse("epi:outcome_create", args=(epi_data.study_population.id,))
        n = models.Outcome.objects.filter(assessment=epi_data.assessment).count()
        resp = make_client(epi_roles.team).post(url, fd.outcome_data(epi_data, **overrides))
        assert resp.status_code == 200
        assert field in resp.context["form"].errors
        assert models.Outcome.objects.filter(assessment=epi_data.assessment).count() == n

    def test_update(self, epi_data, epi_roles, make_client):
        outcome = epi_data.outcome
        url = reverse("epi:outcome_update", args=(outcome.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/outcome_form.html")

        resp = client.post(url, fd.outcome_data(epi_data, name="Renamed"), follow=True)
        assert resp.status_code == 200
        assert resp.redirect_chain[-1][0] == outcome.get_absolute_url()
        outcome.refresh_from_db()
        assert outcome.name == "Renamed"
        assert last_log(outcome).message.startswith("Updated")

    def test_update_invalid(self, epi_data, epi_roles, make_client):
        outcome = epi_data.outcome
        url = reverse("epi:outcome_update", args=(outcome.id,))
        resp = make_client(epi_roles.pm).post(url, fd.outcome_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors
        outcome.refresh_from_db()
        assert outcome.name == "Outcome 1"

    def test_delete(self, epi_data, epi_roles, make_client):
        outcome = epi_data.outcome
        url = reverse("epi:outcome_delete", args=(outcome.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/outcome_confirm_delete.html")

        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == epi_data.study_population.get_absolute_url()
        assert not models.Outcome.objects.filter(id=outcome.id).exists()
        assert not models.Result.objects.filter(id=epi_data.result.id).exists()
        assert models.StudyPopulation.objects.filter(id=epi_data.study_population.id).exists()


@pytest.mark.django_db
class TestComparisonSet:
    def test_create_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:cs_create", args=(epi_data.study_population.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/comparisonset_form.html")
        assert resp.context["study_population"] == epi_data.study_population
        assert resp.context["form"].instance.study_population == epi_data.study_population
        assert len(resp.context["formset"].forms) == 1
        assert list(resp.context["form"].fields["exposure"].queryset) == [epi_data.exposure]

    def test_create(self, epi_data, epi_roles, make_client):
        url = reverse("epi:cs_create", args=(epi_data.study_population.id,))
        resp = make_client(epi_roles.team).post(url, fd.comparison_set_data(epi_data), follow=True)
        assert resp.status_code == 200
        obj = resp.context["object"]
        assert obj.name == "New set"
        assert obj.study_population == epi_data.study_population
        assert obj.outcome is None
        assert obj.exposure == epi_data.exposure
        assert resp.redirect_chain[-1][0] == obj.get_absolute_url()
        assertTemplateUsed(resp, "epi/comparisonset_detail.html")
        groups = list(obj.groups.order_by("group_id"))
        assert [(g.group_id, g.name) for g in groups] == [(0, "Group A"), (1, "Group B")]
        assert last_log(obj).message.startswith("Created")

    def test_create_blank_extra_group(self, epi_data, epi_roles, make_client):
        # unchanged extra rows are saved with the new comparison set
        url = reverse("epi:cs_create", args=(epi_data.study_population.id,))
        rows = [fd.group_row(), fd.blank_group_row()]
        data = fd.comparison_set_data(epi_data, rows=rows)
        resp = make_client(epi_roles.team).post(url, data)
        assert resp.status_code == 302
        obj = models.ComparisonSet.objects.get(name="New set")
        assert obj.groups.count() == 2

    def test_create_outcome_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:cs_outcome_create", args=(epi_data.outcome.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/comparisonset_form.html")
        assert resp.context["outcome"] == epi_data.outcome
        assert resp.context["form"].instance.outcome == epi_data.outcome
        assert list(resp.context["form"].fields["exposure"].queryset) == [epi_data.exposure]

    def test_create_outcome(self, epi_data, epi_roles, make_client):
        url = reverse("epi:cs_outcome_create", args=(epi_data.outcome.id,))
        resp = make_client(epi_roles.team).post(url, fd.comparison_set_data(epi_data), follow=True)
        assert resp.status_code == 200
        obj = resp.context["object"]
        assert obj.outcome == epi_data.outcome
        assert obj.study_population is None
        assert obj.groups.count() == 2

    def test_create_invalid(self, epi_data, epi_roles, make_client):
        url = reverse("epi:cs_create", args=(epi_data.study_population.id,))
        client = make_client(epi_roles.team)
        n = models.ComparisonSet.objects.filter(study_population=epi_data.study_population).count()

        resp = client.post(url, fd.comparison_set_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors

        # exposure must belong to this study population
        other = baker.make("epi.Exposure", study_population__study=epi_data.study)
        resp = client.post(url, fd.comparison_set_data(epi_data, exposure=other.id))
        assert resp.status_code == 200
        assert "exposure" in resp.context["form"].errors

        # at least one group is required
        blank = fd.blank_group_row()
        resp = client.post(url, fd.comparison_set_data(epi_data, rows=[blank]))
        assert resp.status_code == 200
        assert resp.context["formset"].non_form_errors()

        count = models.ComparisonSet.objects.filter(
            study_population=epi_data.study_population
        ).count()
        assert count == n

    def test_update_get(self, epi_data, epi_roles, make_client):
        cs = epi_data.comparison_set
        url = reverse("epi:cs_update", args=(cs.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/comparisonset_form.html")
        assert [f.instance for f in resp.context["formset"].forms] == [
            epi_data.group_1,
            epi_data.group_2,
        ]

        # an extra blank form is shown if there are no groups
        cs.groups.all().delete()
        resp = client.get(url)
        assert len(resp.context["formset"].forms) == 1
        assert not resp.context["formset"].forms[0].instance.pk

    def test_update(self, epi_data, epi_roles, make_client):
        cs = epi_data.comparison_set
        g1, g2 = epi_data.group_1, epi_data.group_2
        url = reverse("epi:cs_update", args=(cs.id,))
        # existing groups are swapped in order; one is renamed and one is unchanged
        unchanged = fd.group_row(
            id=g2.id,
            name="High",
            numeric="2",
            comparative_name="Q2",
            participant_n="50",
            isControl="False",
        )
        renamed = fd.group_row(
            id=g1.id, name="Low renamed", numeric="1", comparative_name="Q1", participant_n="50"
        )
        data = fd.comparison_set_data(epi_data, rows=[unchanged, renamed], initial=2, name="Set 2")
        resp = make_client(epi_roles.pm).post(url, data, follow=True)
        assert resp.status_code == 200
        assert resp.redirect_chain[-1][0] == cs.get_absolute_url()
        cs.refresh_from_db()
        assert cs.name == "Set 2"
        assert [(g.id, g.group_id, g.name) for g in cs.groups.all()] == [
            (g2.id, 0, "High"),
            (g1.id, 1, "Low renamed"),
        ]
        assert last_log(cs).message.startswith("Updated")

    def test_update_delete_group(self, epi_data, epi_roles, make_client):
        cs = epi_data.comparison_set
        g1, g2 = epi_data.group_1, epi_data.group_2
        url = reverse("epi:cs_update", args=(cs.id,))
        rows = [
            fd.group_row(id=g1.id, name="Low", DELETE="on"),
            fd.group_row(id=g2.id, name="High", numeric="2"),
        ]
        resp = make_client(epi_roles.pm).post(
            url, fd.comparison_set_data(epi_data, rows=rows, initial=2)
        )
        assert resp.status_code == 302
        assert [(g.id, g.group_id) for g in cs.groups.all()] == [(g2.id, 0)]

    def test_update_invalid(self, epi_data, epi_roles, make_client):
        cs = epi_data.comparison_set
        url = reverse("epi:cs_update", args=(cs.id,))
        resp = make_client(epi_roles.pm).post(url, fd.comparison_set_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors
        cs.refresh_from_db()
        assert cs.name == "Comparison set 1"

    def test_update_outcome_set(self, epi_data, epi_roles, outcome_set, make_client):
        cs, groups = outcome_set
        url = reverse("epi:cs_update", args=(cs.id,))
        rows = [fd.group_row(id=g.id, name=g.name, sex="B") for g in groups]
        resp = make_client(epi_roles.pm).post(
            url, fd.comparison_set_data(epi_data, rows=rows, initial=2, name="Outcome set 2")
        )
        assert resp.status_code == 302
        cs.refresh_from_db()
        assert cs.name == "Outcome set 2"
        assert cs.outcome == epi_data.outcome

    def test_delete(self, epi_data, epi_roles, outcome_set, make_client):
        cs = epi_data.comparison_set
        url = reverse("epi:cs_delete", args=(cs.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/comparisonset_confirm_delete.html")

        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == epi_data.study_population.get_absolute_url()
        assert not models.ComparisonSet.objects.filter(id=cs.id).exists()
        assert not models.Group.objects.filter(id=epi_data.group_1.id).exists()

    def test_delete_outcome_set(self, epi_data, epi_roles, outcome_set, make_client):
        cs, _ = outcome_set
        resp = make_client(epi_roles.pm).post(reverse("epi:cs_delete", args=(cs.id,)))
        assert resp.status_code == 302
        assert resp.url == epi_data.outcome.get_absolute_url()
        assert not models.ComparisonSet.objects.filter(id=cs.id).exists()


@pytest.mark.django_db
class TestGroup:
    def test_update_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:g_update", args=(epi_data.group_1.id,))
        resp = make_client(epi_roles.pm).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/group_form.html")
        assert [f.instance for f in resp.context["formset"].forms[:1]] == [epi_data.description]

    def test_update(self, epi_data, epi_roles, make_client):
        group = epi_data.group_1
        desc = epi_data.description
        url = reverse("epi:g_update", args=(group.id,))
        existing = fd.description_row(id=desc.id, description="Age renamed", mean="40")
        new = fd.description_row(description="Weight")
        data = fd.group_update_data(epi_data, rows=[existing, new], initial=1, name="Low 2")
        resp = make_client(epi_roles.pm).post(url, data, follow=True)
        assert resp.status_code == 200
        assert resp.redirect_chain[-1][0] == group.get_absolute_url()
        assertTemplateUsed(resp, "epi/group_detail.html")
        group.refresh_from_db()
        assert group.name == "Low 2"
        assert sorted(group.descriptions.values_list("description", flat=True)) == [
            "Age renamed",
            "Weight",
        ]
        assert last_log(group).message.startswith("Updated")

    def test_update_delete_description(self, epi_data, epi_roles, make_client):
        group = epi_data.group_1
        desc = epi_data.description
        url = reverse("epi:g_update", args=(group.id,))
        rows = [fd.description_row(id=desc.id, description="Age", DELETE="on")]
        resp = make_client(epi_roles.pm).post(
            url, fd.group_update_data(epi_data, rows=rows, initial=1)
        )
        assert resp.status_code == 302
        assert group.descriptions.count() == 0

    def test_update_invalid(self, epi_data, epi_roles, make_client):
        group = epi_data.group_1
        url = reverse("epi:g_update", args=(group.id,))
        client = make_client(epi_roles.pm)

        resp = client.post(url, fd.group_update_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors

        # invalid numerical description
        rows = [fd.description_row(description="", mean="not-a-number")]
        resp = client.post(url, fd.group_update_data(epi_data, rows=rows))
        assert resp.status_code == 200
        assert any(resp.context["formset"].errors)

        group.refresh_from_db()
        assert group.name == "Low"
        assert group.descriptions.count() == 1


@pytest.mark.django_db
class TestResult:
    def test_create_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:result_create", args=(epi_data.outcome.id,))
        resp = make_client(epi_roles.team).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/result_form.html")
        assert resp.context["outcome"] == epi_data.outcome
        assert resp.context["form"].instance.outcome == epi_data.outcome
        assert len(resp.context["formset"].forms) == 1

    def test_create_get_initial(self, epi_data, epi_roles, make_client):
        url = reverse("epi:result_create", args=(epi_data.outcome.id,))
        resp = make_client(epi_roles.team).get(url, {"initial": epi_data.result.id})
        assert resp.status_code == 200
        initial = resp.context["form"].initial
        assert initial["name"] == "Result 1"
        assert list(initial["factors_applied"]) == [epi_data.adjustment_factor.id]
        assert list(initial["factors_considered"]) == []

    def test_create(self, epi_data, epi_roles, make_client):
        considered = baker.make(
            "epi.AdjustmentFactor", assessment=epi_data.assessment, description="BMI"
        )
        url = reverse("epi:result_create", args=(epi_data.outcome.id,))
        data = fd.result_data(epi_data, factors_considered=[considered.id])
        resp = make_client(epi_roles.team).post(url, data, follow=True)
        assert resp.status_code == 200
        obj = resp.context["object"]
        assert obj.name == "New result"
        assert obj.outcome == epi_data.outcome
        assert obj.comparison_set == epi_data.comparison_set
        assert resp.redirect_chain[-1][0] == obj.get_absolute_url()
        assertTemplateUsed(resp, "epi/result_detail.html")
        assert list(obj.factors_applied) == [epi_data.adjustment_factor]
        assert list(obj.factors_considered) == [considered]
        assert list(obj.resulttags.all()) == [epi_data.effect_tag]
        group_results = obj.results.order_by("group__group_id")
        assert [(gr.group, gr.is_main_finding) for gr in group_results] == [
            (epi_data.group_1, False),
            (epi_data.group_2, True),
        ]
        assert last_log(obj).message.startswith("Created")

    def test_create_invalid(self, epi_data, epi_roles, make_client):
        url = reverse("epi:result_create", args=(epi_data.outcome.id,))
        client = make_client(epi_roles.team)
        n = models.Result.objects.filter(outcome=epi_data.outcome).count()
        g1, g2 = epi_data.group_1, epi_data.group_2

        resp = client.post(url, fd.result_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors

        # comparison set must belong to the outcome or its study population
        other = baker.make("epi.ComparisonSet", study_population__study=epi_data.study)
        resp = client.post(url, fd.result_data(epi_data, comparison_set=other.id))
        assert resp.status_code == 200
        assert "comparison_set" in resp.context["form"].errors

        # at least one group result
        blank = {"group": "", "p_value_qualifier": constants.PValueQualifier.EQ}
        resp = client.post(url, fd.result_data(epi_data, rows=[blank]))
        assert resp.status_code == 200
        assert resp.context["formset"].non_form_errors()

        # all groups of the comparison set are required
        resp = client.post(url, fd.result_data(epi_data, rows=[fd.group_result_row(g1)]))
        assert "Missing group(s) in this comparison set" in str(
            resp.context["formset"].non_form_errors()
        )

        # a single main finding
        rows = [
            fd.group_result_row(g1, is_main_finding="on"),
            fd.group_result_row(g2, is_main_finding="on"),
        ]
        resp = client.post(url, fd.result_data(epi_data, rows=rows))
        assert "Only one-group can be the main-finding." in str(
            resp.context["formset"].non_form_errors()
        )

        assert models.Result.objects.filter(outcome=epi_data.outcome).count() == n

    def test_update_get(self, epi_data, epi_roles, make_client):
        url = reverse("epi:result_update", args=(epi_data.result.id,))
        resp = make_client(epi_roles.pm).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/result_form.html")
        assert resp.context["object"] == epi_data.result
        assert len(resp.context["formset"].forms) == 2
        assert resp.context["form"].fields["comparison_set"].widget.attrs["disabled"]
        assert list(resp.context["form"].fields["factors_applied"].initial) == [
            epi_data.adjustment_factor
        ]

    def test_update(self, epi_data, epi_roles, make_client):
        result = epi_data.result
        gr1, gr2 = epi_data.group_results
        considered = baker.make(
            "epi.AdjustmentFactor", assessment=epi_data.assessment, description="BMI"
        )
        url = reverse("epi:result_update", args=(result.id,))
        rows = [
            fd.group_result_row(epi_data.group_1, id=gr1.id, estimate="3"),
            fd.group_result_row(epi_data.group_2, id=gr2.id, is_main_finding="on"),
        ]
        data = fd.result_data(
            epi_data,
            rows=rows,
            initial=2,
            name="Renamed",
            factors_applied=[],
            factors_considered=[epi_data.adjustment_factor.id, considered.id],
        )
        resp = make_client(epi_roles.pm).post(url, data, follow=True)
        assert resp.status_code == 200
        assert resp.redirect_chain[-1][0] == result.get_absolute_url()
        result.refresh_from_db()
        assert result.name == "Renamed"
        assert list(result.factors_applied) == []
        assert set(result.factors_considered) == {epi_data.adjustment_factor, considered}
        gr1.refresh_from_db()
        assert gr1.estimate == 3
        assert last_log(result).message.startswith("Updated")

    def test_update_change_comparison_set(self, epi_data, epi_roles, outcome_set, make_client):
        # group results for groups outside the selected comparison set are removed
        result = epi_data.result
        cs, groups = outcome_set
        url = reverse("epi:result_update", args=(result.id,))
        rows = [fd.group_result_row(g, estimate="4") for g in groups]
        data = fd.result_data(epi_data, rows=rows, comparison_set=cs.id)
        resp = make_client(epi_roles.pm).post(url, data)
        assert resp.status_code == 302
        result.refresh_from_db()
        assert result.comparison_set == cs
        assert sorted(result.results.values_list("group_id", flat=True)) == sorted(
            g.id for g in groups
        )

    def test_update_invalid(self, epi_data, epi_roles, make_client):
        result = epi_data.result
        url = reverse("epi:result_update", args=(result.id,))
        resp = make_client(epi_roles.pm).post(url, fd.result_data(epi_data, name=""))
        assert resp.status_code == 200
        assert "name" in resp.context["form"].errors
        result.refresh_from_db()
        assert result.name == "Result 1"

    def test_delete(self, epi_data, epi_roles, make_client):
        result = epi_data.result
        url = reverse("epi:result_delete", args=(result.id,))
        client = make_client(epi_roles.pm)
        resp = client.get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, "epi/result_confirm_delete.html")

        resp = client.post(url)
        assert resp.status_code == 302
        assert resp.url == epi_data.outcome.get_absolute_url()
        assert not models.Result.objects.filter(id=result.id).exists()
        assert not models.GroupResult.objects.filter(result_id=result.id).exists()


@pytest.mark.django_db
class TestDetails:
    # detail content is rendered by javascript; check the page context and available actions
    @staticmethod
    def cases(d):
        return {
            "sp": (
                d.study_population,
                "epi:sp_detail",
                "studypopulation",
                ["sp_update", "sp_delete"],
            ),
            "exp": (d.exposure, "epi:exp_detail", "exposure", ["exp_update", "exp_delete"]),
            "outcome": (
                d.outcome,
                "epi:outcome_detail",
                "outcome",
                ["outcome_update", "outcome_delete"],
            ),
            "cs": (d.comparison_set, "epi:cs_detail", "comparisonset", ["cs_update", "cs_delete"]),
            "group": (d.group_1, "epi:g_detail", "group", ["g_update"]),
            "result": (d.result, "epi:result_detail", "result", ["result_update", "result_delete"]),
        }

    @pytest.mark.parametrize("key", ["sp", "exp", "outcome", "cs", "group", "result"])
    def test_detail(self, epi_data, epi_roles, make_client, key):
        obj, name, template, actions = self.cases(epi_data)[key]
        url = reverse(name, args=(obj.id,))

        resp = make_client(epi_roles.reviewer).get(url)
        assert resp.status_code == 200
        assertTemplateUsed(resp, f"epi/{template}_detail.html")
        assert resp.context["object"] == obj
        assert resp.context["assessment"] == epi_data.assessment
        assert not resp.context["obj_perms"]["edit"]
        content = resp.content.decode()
        assert f"const id = {obj.id};" in content
        for action in actions:
            assert reverse(f"epi:{action}", args=(obj.id,)) not in content

        resp = make_client(epi_roles.team).get(url)
        assert resp.context["obj_perms"]["edit"]
        content = resp.content.decode()
        for action in actions:
            assert reverse(f"epi:{action}", args=(obj.id,)) in content

    def test_set_actions(self, epi_data, epi_roles, make_client):
        # comparison sets are created on the study population, or on the outcome for some designs
        d = epi_data
        client = make_client(epi_roles.team)
        sp_url = reverse("epi:sp_detail", args=(d.study_population.id,))
        outcome_url = reverse("epi:outcome_detail", args=(d.outcome.id,))
        sp_actions = [reverse("epi:cs_create", args=(d.study_population.id,))]
        outcome_actions = [reverse("epi:cs_outcome_create", args=(d.outcome.id,))]

        content = client.get(sp_url).content.decode()
        assert all(action in content for action in sp_actions)
        content = client.get(outcome_url).content.decode()
        assert not any(action in content for action in outcome_actions)

        d.study_population.design = constants.Design.CC
        d.study_population.save()
        content = client.get(sp_url).content.decode()
        assert not any(action in content for action in sp_actions)
        content = client.get(outcome_url).content.decode()
        assert all(action in content for action in outcome_actions)


@pytest.mark.django_db
class TestTimeSpentEditing:
    # check that time spent editing is captured for this app
    def post_with_timing(self, client, url, data):
        client.get(url)
        time.sleep(0.05)
        resp = client.post(url, data=data, follow=True)
        assert resp.status_code == 200
        return resp

    def test_create_views(self, epi_data, epi_roles, make_client):
        d = epi_data
        client = make_client(epi_roles.team)
        cases = [
            ("epi:sp_create", d.study.id, fd.study_population_data(d)),
            ("epi:exp_create", d.study_population.id, fd.exposure_data(d)),
            ("epi:outcome_create", d.study_population.id, fd.outcome_data(d)),
            ("epi:cs_create", d.study_population.id, fd.comparison_set_data(d)),
            ("epi:cs_outcome_create", d.outcome.id, fd.comparison_set_data(d)),
            ("epi:result_create", d.outcome.id, fd.result_data(d)),
        ]
        for name, pk, data in cases:
            resp = self.post_with_timing(client, reverse(name, args=(pk,)), data)
            check_timespent(resp.context["object"])

    def test_update_views(self, epi_data, epi_roles, make_client):
        d = epi_data
        client = make_client(epi_roles.pm)
        rows = [
            fd.group_result_row(g, id=gr.id)
            for g, gr in zip((d.group_1, d.group_2), d.group_results, strict=True)
        ]
        cases = [
            (d.study_population, "epi:sp_update", fd.study_population_data(d)),
            (d.outcome, "epi:outcome_update", fd.outcome_data(d)),
            (d.result, "epi:result_update", fd.result_data(d, rows=rows, initial=2)),
            (d.group_1, "epi:g_update", fd.group_update_data(d)),
        ]
        for obj, name, data in cases:
            resp = self.post_with_timing(client, reverse(name, args=(obj.id,)), data)
            seconds = check_timespent(obj).seconds
            assert seconds > 0
            assert resp.context["object"] == obj
