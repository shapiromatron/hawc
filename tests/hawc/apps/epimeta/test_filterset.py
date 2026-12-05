import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from model_bakery import baker

from hawc.apps.epimeta import filterset, models

from .data import build_epimeta_data


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


@pytest.mark.django_db
class TestMetaResultFilterSet:
    def _filterset(self, assessment, user, data=None):
        return filterset.MetaResultFilterSet(
            data=data or {},
            queryset=models.MetaResult.objects.all(),
            assessment=assessment,
            request=_request(user),
        )

    @pytest.mark.parametrize(
        ("field", "value", "expected"),
        [
            ("label", "result 1", 1),
            ("label", "nope", 0),
            ("protocol", "protocol", 1),
            ("protocol", "nope", 0),
            ("health_outcome", "ASTH", 1),
            ("health_outcome", "cancer", 0),
            ("exposure_name", "folic", 1),
            ("exposure_name", "nope", 0),
        ],
    )
    def test_text_filters(self, meta_data, meta_roles, field, value, expected):
        fs = self._filterset(meta_data.assessment, meta_roles.pm, {field: value})
        assert fs.qs.count() == expected

    def test_studies_filter(self, meta_data, meta_roles):
        other = baker.make("study.Study", assessment=meta_data.assessment, epi_meta=True)
        fs = self._filterset(meta_data.assessment, meta_roles.pm, {"studies": [meta_data.study.id]})
        assert list(fs.qs) == [meta_data.result]
        fs = self._filterset(meta_data.assessment, meta_roles.pm, {"studies": [other.id]})
        assert fs.qs.count() == 0

    def test_ordering(self, meta_data, meta_roles):
        second = build_epimeta_data(meta_data.assessment, short_citation="Aaa et al. 1999")
        second.result.label = "Another result"
        second.result.estimate = 3.0
        second.result.save()
        first, other = meta_data.result, second.result
        for order_by, expected in [
            ("study", [other, first]),
            ("meta_result", [other, first]),
            ("estimate", [first, other]),
        ]:
            fs = self._filterset(meta_data.assessment, meta_roles.pm, {"order_by": order_by})
            assert list(fs.qs) == expected, order_by

    def test_other_assessment_excluded(self, meta_data, meta_roles):
        other = build_epimeta_data()
        fs = self._filterset(meta_data.assessment, meta_roles.admin)
        assert list(fs.qs) == [meta_data.result]
        fs = self._filterset(other.assessment, meta_roles.admin)
        assert list(fs.qs) == [other.result]

    def test_published_only_for_non_editors(self, meta_data, meta_roles):
        meta_data.study.published = False
        meta_data.study.save()

        for user in (meta_roles.pm, meta_roles.team):
            assert self._filterset(meta_data.assessment, user).qs.count() == 1
        for user in (meta_roles.reviewer, AnonymousUser()):
            assert self._filterset(meta_data.assessment, user).qs.count() == 0

    def test_form_filters(self, meta_data, meta_roles):
        form = self._filterset(meta_data.assessment, meta_roles.pm).form
        aid = meta_data.assessment.id
        assert form.fields["studies"].widget.filters == {"assessment_id": aid, "epi_meta": True}
        assert form.fields["protocol"].widget.filters["study__assessment_id"] == aid
        for field in ("label", "health_outcome", "exposure_name"):
            assert form.fields[field].widget.filters["protocol__study__assessment_id"] == aid
