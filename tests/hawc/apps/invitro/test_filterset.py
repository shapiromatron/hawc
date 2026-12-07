import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from model_bakery import baker

from hawc.apps.invitro import filterset, models

from .data import build_invitro_data


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


@pytest.mark.django_db
class TestEndpointFilterSet:
    def _filterset(self, assessment, user, data=None):
        return filterset.EndpointFilterSet(
            data=data or {},
            queryset=models.IVEndpoint.objects.all(),
            assessment=assessment,
            request=_request(user),
        )

    @pytest.mark.parametrize(
        ("field", "value", "expected"),
        [
            ("name", "endpoint 1", 1),
            ("name", "nope", 0),
            ("chemical", "bisphenol", 1),
            ("chemical", "aspirin", 0),
            ("cas", "80-05", 1),
            ("cell_type", "hela", 1),
            ("tissue", "cervix", 1),
            ("tissue", "liver", 0),
            ("effect", "viab", 1),
            ("response_units", "control", 1),
            ("response_units", "counts", 0),
        ],
    )
    def test_text_filters(self, iv_data, iv_roles, field, value, expected):
        fs = self._filterset(iv_data.assessment, iv_roles.pm, {field: value})
        assert fs.qs.count() == expected

    def test_studies_filter(self, iv_data, iv_roles):
        other = baker.make("study.Study", assessment=iv_data.assessment, in_vitro=True)
        fs = self._filterset(iv_data.assessment, iv_roles.pm, {"studies": [iv_data.study.id]})
        assert list(fs.qs) == [iv_data.endpoint]
        fs = self._filterset(iv_data.assessment, iv_roles.pm, {"studies": [other.id]})
        assert fs.qs.count() == 0

    def test_dose_units_filter(self, iv_data, iv_roles):
        data = {"dose_units": iv_data.dose_units.id}
        assert self._filterset(iv_data.assessment, iv_roles.pm, data).qs.count() == 1
        other_units = baker.make("assessment.DoseUnits", name="other")
        # not a valid choice for this assessment, so the form is invalid and filters nothing
        fs = self._filterset(iv_data.assessment, iv_roles.pm, {"dose_units": other_units.id})
        assert fs.form.is_valid() is False

    def test_ordering(self, iv_data, iv_roles):
        second = build_invitro_data(iv_data.assessment, short_citation="Aaa et al. 1999")
        fs = self._filterset(iv_data.assessment, iv_roles.pm, {"order_by": "study"})
        assert list(fs.qs) == [second.endpoint, iv_data.endpoint]

    def test_other_assessment_excluded(self, iv_data, iv_roles):
        other = build_invitro_data()
        fs = self._filterset(iv_data.assessment, iv_roles.admin)
        assert list(fs.qs) == [iv_data.endpoint]
        fs = self._filterset(other.assessment, iv_roles.admin)
        assert list(fs.qs) == [other.endpoint]

    def test_published_only_for_non_editors(self, iv_data, iv_roles):
        iv_data.study.published = False
        iv_data.study.save()

        for user in (iv_roles.pm, iv_roles.team):
            assert self._filterset(iv_data.assessment, user).qs.count() == 1
        for user in (iv_roles.reviewer, AnonymousUser()):
            assert self._filterset(iv_data.assessment, user).qs.count() == 0

    def test_form_filters(self, iv_data, iv_roles):
        form = self._filterset(iv_data.assessment, iv_roles.pm).form
        assert list(form.fields["dose_units"].queryset) == [iv_data.dose_units]
        assessment_filter = {"study__assessment_id": iv_data.assessment.id}
        endpoint_filter = {"experiment__study__assessment_id": iv_data.assessment.id}
        for field in ("name", "effect", "response_units"):
            assert endpoint_filter.items() <= form.fields[field].widget.filters.items()
        for field in ("chemical", "cas", "cell_type", "tissue"):
            assert assessment_filter.items() <= form.fields[field].widget.filters.items()
