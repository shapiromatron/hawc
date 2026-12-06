from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from django.contrib.auth.models import AnonymousUser
from django.http import QueryDict
from django.test import RequestFactory
from model_bakery import baker

from hawc.apps.epi import constants, filterset, models


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


@pytest.mark.django_db
class TestOutcomeFilterSet:
    def _filterset(self, epi_data, user, data=None, assessment=None):
        return filterset.OutcomeFilterSet(
            data=QueryDict(urlencode(data or {}, doseq=True)),
            queryset=models.Outcome.objects.all(),
            assessment=assessment or epi_data.assessment,
            request=_request(user),
        )

    @pytest.fixture
    def second(self, epi_data):
        """An outcome in a second study with different attributes for every filter."""
        study = baker.make(
            "study.Study",
            assessment=epi_data.assessment,
            epi=True,
            published=True,
            short_citation="Bar et al. 2019",
        )
        country = baker.make("epi.Country", code="ZZ", name="Atlantis")
        population = baker.make(
            "epi.StudyPopulation",
            study=study,
            name="Workers",
            design=constants.Design.CC,
            age_profile="Children",
            source="Occupational",
            countries=[country],
        )
        units = baker.make("assessment.DoseUnits", name="mg/L")
        baker.make(
            "epi.Exposure",
            study_population=population,
            metric="Drinking water",
            metric_units=units,
        )
        outcome = baker.make(
            "epi.Outcome",
            assessment=epi_data.assessment,
            study_population=population,
            name="Liver damage",
            system="Hepatic",
            effect="Cancer",
            effect_subtype="Melanoma",
            diagnostic=constants.Diagnostic.SR,
        )
        return SimpleNamespace(outcome=outcome, units=units)

    def test_all(self, epi_data, epi_roles, second):
        fs = self._filterset(epi_data, epi_roles.pm)
        assert set(fs.qs) == {epi_data.outcome, second.outcome}

    @pytest.mark.parametrize(
        ("field", "value", "expected"),
        [
            ("name", "OUTCOME", "first"),
            ("name", "liver", "second"),
            ("name", "nope", None),
            ("study_population", "popul", "first"),
            ("study_population", "work", "second"),
            ("metric", "concentration", "first"),
            ("metric", "water", "second"),
            ("age_profile", "adult", "first"),
            ("age_profile", "child", "second"),
            ("source", "registry", "first"),
            ("source", "occupational", "second"),
            ("country", "united", "first"),
            ("country", "atlantis", "second"),
            ("system", "cardio", "first"),
            ("system", "hepat", "second"),
            ("effect", "pressure", "first"),
            ("effect", "cancer", "second"),
            ("effect_subtype", "systolic", "first"),
            ("effect_subtype", "melanoma", "second"),
        ],
    )
    def test_text_filters(self, epi_data, epi_roles, second, field, value, expected):
        fs = self._filterset(epi_data, epi_roles.pm, {field: value})
        expected_qs = (
            [] if expected is None else [{"first": epi_data, "second": second}[expected].outcome]
        )
        assert list(fs.qs) == expected_qs

    def test_design(self, epi_data, epi_roles, second):
        fs = self._filterset(epi_data, epi_roles.pm, {"design": ["CC"]})
        assert list(fs.qs) == [second.outcome]
        fs = self._filterset(epi_data, epi_roles.pm, {"design": ["CO", "CC"]})
        assert set(fs.qs) == {epi_data.outcome, second.outcome}

    def test_diagnostic(self, epi_data, epi_roles, second):
        fs = self._filterset(epi_data, epi_roles.pm, {"diagnostic": ["3"]})
        assert list(fs.qs) == [second.outcome]
        fs = self._filterset(epi_data, epi_roles.pm, {"diagnostic": ["2"]})
        assert list(fs.qs) == [epi_data.outcome]

    def test_studies(self, epi_data, epi_roles, second):
        fs = self._filterset(epi_data, epi_roles.pm, {"studies": [epi_data.study.id]})
        assert list(fs.qs) == [epi_data.outcome]

    def test_metric_units(self, epi_data, epi_roles, second):
        fs = self._filterset(epi_data, epi_roles.pm, {"metric_units": second.units.id})
        assert list(fs.qs) == [second.outcome]
        fs = self._filterset(epi_data, epi_roles.pm, {"metric_units": epi_data.units.id})
        assert list(fs.qs) == [epi_data.outcome]

    def test_ordering(self, epi_data, epi_roles, second):
        outcomes = {"first": epi_data.outcome, "second": second.outcome}
        # default order is by study citation
        fs = self._filterset(epi_data, epi_roles.pm)
        assert list(fs.qs) == [outcomes["second"], outcomes["first"]]
        orderings = {
            "study": ["second", "first"],
            "study_population": ["first", "second"],
            "outcome_name": ["second", "first"],
            "system": ["first", "second"],
            "effect": ["first", "second"],
            "diagnostic": ["first", "second"],
        }
        for key, expected in orderings.items():
            fs = self._filterset(epi_data, epi_roles.pm, {"order_by": key})
            assert [outcomes[e] for e in expected] == list(fs.qs), key

    def test_published_only_for_non_editors(self, epi_data, epi_roles):
        epi_data.study.published = False
        epi_data.study.save()

        assert self._filterset(epi_data, epi_roles.pm).qs.count() == 1
        assert self._filterset(epi_data, epi_roles.team).qs.count() == 1
        assert self._filterset(epi_data, epi_roles.reviewer).qs.count() == 0
        assert self._filterset(epi_data, epi_roles.other).qs.count() == 0
        assert self._filterset(epi_data, AnonymousUser()).qs.count() == 0

    def test_other_assessment_excluded(self, epi_data, epi_roles):
        other = baker.make("assessment.Assessment")
        fs = self._filterset(epi_data, epi_roles.admin, assessment=other)
        assert fs.qs.count() == 0

    def test_form(self, epi_data, epi_roles, second):
        baker.make("study.Study", assessment=epi_data.assessment, epi=False)
        baker.make("study.Study", epi=True)
        other_units = baker.make("assessment.DoseUnits", name="unused")
        assessment_id = epi_data.assessment.id
        form = self._filterset(epi_data, epi_roles.pm).form

        assert set(form.fields["studies"].queryset) == {
            epi_data.study,
            second.outcome.study_population.study,
        }
        assert form.fields["studies"].widget.filters == {
            "assessment_id": assessment_id,
            "epi": True,
        }
        assert set(form.fields["metric_units"].queryset) == {epi_data.units, second.units}
        assert other_units not in form.fields["metric_units"].queryset
        assert form.fields["metric"].widget.filters == {
            "field": "metric",
            "study_population__study__assessment_id": assessment_id,
        }
        assert form.fields["country"].widget.filters == {
            "field": "name",
            "studypopulation__study__assessment_id": assessment_id,
        }
        for field, name in (
            ("study_population", "name"),
            ("age_profile", "age_profile"),
            ("source", "source"),
        ):
            assert form.fields[field].widget.filters == {
                "field": name,
                "study__assessment_id": assessment_id,
            }
        for field in ("name", "system", "effect", "effect_subtype"):
            assert form.fields[field].widget.filters == {
                "field": field,
                "study_population__study__assessment_id": assessment_id,
            }
