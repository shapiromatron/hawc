import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from model_bakery import baker

from hawc.apps.epiv2 import constants, filterset, models


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


@pytest.mark.django_db
class TestOutcomeFilterSet:
    def _filterset(self, epiv2_data, user, data=None, assessment=None):
        return filterset.OutcomeFilterSet(
            data=data or {},
            queryset=models.Outcome.objects.all(),
            assessment=assessment or epiv2_data.assessment,
            request=_request(user),
        )

    @pytest.fixture
    def second(self, epiv2_data):
        """An outcome in a second study, with a different design, system and endpoint."""
        study = baker.make(
            "study.Study",
            assessment=epiv2_data.assessment,
            epi=True,
            published=True,
            short_citation="Bar et al. 2019",
        )
        design = baker.make(
            "epiv2.Design",
            study=study,
            study_design=constants.StudyDesign.CC,
            age_profile=[],
        )
        return baker.make(
            "epiv2.Outcome",
            design=design,
            system=constants.HealthOutcomeSystem.HP,
            effect="Liver",
            endpoint="ALT",
        )

    def test_all(self, epiv2_data, epiv2_roles, second):
        fs = self._filterset(epiv2_data, epiv2_roles.pm)
        assert set(fs.qs) == {epiv2_data.outcome, second}

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("syst", "outcome"),
            ("ALT", "second"),
            ("SYSTOLIC", "outcome"),
            ("nope", None),
        ],
    )
    def test_name(self, epiv2_data, epiv2_roles, second, name, expected):
        fs = self._filterset(epiv2_data, epiv2_roles.pm, {"name": name})
        expected_qs = (
            []
            if expected is None
            else [{"outcome": epiv2_data.outcome, "second": second}[expected]]
        )
        assert list(fs.qs) == expected_qs

    def test_design(self, epiv2_data, epiv2_roles, second):
        fs = self._filterset(epiv2_data, epiv2_roles.pm, {"design": ["CC"]})
        assert list(fs.qs) == [second]
        fs = self._filterset(epiv2_data, epiv2_roles.pm, {"design": ["CO", "CC"]})
        assert set(fs.qs) == {epiv2_data.outcome, second}

    def test_system(self, epiv2_data, epiv2_roles, second):
        fs = self._filterset(epiv2_data, epiv2_roles.pm, {"system": "HP"})
        assert list(fs.qs) == [second]

    def test_studies(self, epiv2_data, epiv2_roles, second):
        fs = self._filterset(epiv2_data, epiv2_roles.pm, {"studies": [epiv2_data.study.id]})
        assert list(fs.qs) == [epiv2_data.outcome]

    def test_ordering(self, epiv2_data, epiv2_roles, second):
        # default order is by study citation
        fs = self._filterset(epiv2_data, epiv2_roles.pm)
        assert list(fs.qs) == [second, epiv2_data.outcome]
        fs = self._filterset(epiv2_data, epiv2_roles.pm, {"order_by": "endpoint"})
        assert list(fs.qs) == [second, epiv2_data.outcome]
        fs = self._filterset(epiv2_data, epiv2_roles.pm, {"order_by": "-endpoint"})
        assert list(fs.qs) == [epiv2_data.outcome, second]

    def test_published_only_for_non_editors(self, epiv2_data, epiv2_roles):
        epiv2_data.study.published = False
        epiv2_data.study.save()

        assert self._filterset(epiv2_data, epiv2_roles.pm).qs.count() == 1
        assert self._filterset(epiv2_data, epiv2_roles.team).qs.count() == 1
        assert self._filterset(epiv2_data, epiv2_roles.reviewer).qs.count() == 0
        assert self._filterset(epiv2_data, AnonymousUser()).qs.count() == 0

    def test_other_assessment_excluded(self, epiv2_data, epiv2_roles):
        other = baker.make("assessment.Assessment")
        fs = self._filterset(epiv2_data, epiv2_roles.admin, assessment=other)
        assert fs.qs.count() == 0

    def test_form_studies_filtered(self, epiv2_data, epiv2_roles):
        baker.make("study.Study", assessment=epiv2_data.assessment, epi=False)
        baker.make("study.Study", epi=True)
        form = self._filterset(epiv2_data, epiv2_roles.pm).form
        assert set(form.fields["studies"].queryset) == {epiv2_data.study}
        assert form.fields["studies"].widget.filters == {
            "assessment_id": epiv2_data.assessment.id,
            "epi": True,
        }
