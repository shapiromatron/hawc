import pytest
from django.urls import reverse

CASES = [
    ("criteria", "inclusion", "Adult"),
    ("country", "country", "United States"),
    ("adjustmentfactor", "adjustment_factor", "Age"),
    ("ethnicity", "ethnicity", None),
    ("resultmetric", "metric", None),
    ("studypopulation", "study_population", "Population 1"),
    ("outcome", "outcome", "Outcome 1"),
    ("comparisonset", "comparison_set", "Comparison set 1"),
    ("exposure", "exposure", "Exposure 1"),
    ("groupnumericaldescriptions", "description", None),
    ("result", "result", "Result 1"),
]


@pytest.mark.django_db
class TestEpiAdmin:
    @pytest.mark.parametrize(("model", "attr", "term"), CASES)
    def test_changelist(self, epi_data, epi_roles, make_client, model, attr, term):
        client = make_client(epi_roles.admin)
        url = reverse(f"admin:epi_{model}_changelist")
        resp = client.get(url)
        assert resp.status_code == 200
        assert getattr(epi_data, attr) in resp.context["cl"].result_list
        if term:
            resp = client.get(url, {"q": term})
            assert resp.status_code == 200
            assert getattr(epi_data, attr) in resp.context["cl"].result_list
            resp = client.get(url, {"q": "no matching text"})
            assert list(resp.context["cl"].result_list) == []

    @pytest.mark.parametrize(("model", "attr", "term"), CASES)
    def test_change_form(self, epi_data, epi_roles, make_client, model, attr, term):
        client = make_client(epi_roles.admin)
        obj = getattr(epi_data, attr)
        resp = client.get(reverse(f"admin:epi_{model}_change", args=(obj.pk,)))
        assert resp.status_code == 200

    def test_inlines(self, epi_data, epi_roles, make_client):
        client = make_client(epi_roles.admin)
        resp = client.get(
            reverse("admin:epi_comparisonset_change", args=(epi_data.comparison_set.pk,))
        )
        (formset,) = [fs for fs in resp.context["inline_admin_formsets"]]
        assert len(formset.formset.forms) == 2  # no extra forms
        resp = client.get(reverse("admin:epi_exposure_change", args=(epi_data.exposure.pk,)))
        (formset,) = [fs for fs in resp.context["inline_admin_formsets"]]
        assert [f.instance for f in formset.formset.forms] == [epi_data.central_tendency]
        resp = client.get(reverse("admin:epi_result_change", args=(epi_data.result.pk,)))
        (formset,) = [fs for fs in resp.context["inline_admin_formsets"]]
        assert {f.instance for f in formset.formset.forms} == set(epi_data.group_results)

    def test_non_staff_denied(self, epi_data, epi_roles, make_client):
        url = reverse("admin:epi_outcome_changelist")
        assert make_client(epi_roles.pm).get(url).status_code == 302
        assert make_client().get(url).status_code == 302
