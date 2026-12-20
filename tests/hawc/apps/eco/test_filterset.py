import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.utils import timezone
from model_bakery import baker

from hawc.apps.eco import filterset, models


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


@pytest.mark.django_db
class TestNestedTermFilterSet:
    def test_has_query(self, eco_terms):
        qs = models.NestedTerm.objects.all()
        assert filterset.NestedTermFilterSet(data={}, queryset=qs).has_query is False
        fs = filterset.NestedTermFilterSet(data={"name__contains": "Par"}, queryset=qs)
        assert fs.has_query is True

    def test_filter(self, eco_terms):
        qs = models.NestedTerm.objects.all()
        fs = filterset.NestedTermFilterSet(data={"name__contains": "Par"}, queryset=qs)
        assert list(fs.qs) == [eco_terms.parent]

    def test_excludes_deprecated(self, eco_terms):
        models.NestedTerm.objects.filter(pk=eco_terms.parent.pk).update(
            deprecated_on=timezone.now()
        )
        qs = models.NestedTerm.objects.all()
        fs = filterset.NestedTermFilterSet(data={}, queryset=qs)
        assert set(fs.qs) == {eco_terms.child, eco_terms.other}


@pytest.mark.django_db
class TestResultFilterSet:
    def _filterset(self, eco_data, user, data=None):
        return filterset.ResultFilterSet(
            data=data or {},
            queryset=models.Result.objects.all(),
            assessment=eco_data.assessment,
            request=_request(user),
        )

    @pytest.mark.parametrize(
        ("search", "expected"),
        [
            ("Result 1", 1),
            ("Cause 1", 1),
            ("Child", 1),  # cause term
            ("Effect 1", 1),
            ("Other", 1),  # effect term
            ("Foo et al", 1),  # study
            ("Design 1", 1),
            ("no-match", 0),
        ],
    )
    def test_search(self, eco_data, eco_roles, search, expected):
        fs = self._filterset(eco_data, eco_roles.pm, {"search": search})
        assert fs.qs.count() == expected

    def test_published_only_for_non_editors(self, eco_data, eco_roles):
        eco_data.study.published = False
        eco_data.study.save()

        fs = self._filterset(eco_data, eco_roles.pm)
        assert fs.qs.count() == 1

        fs = self._filterset(eco_data, eco_roles.reviewer)
        assert fs.qs.count() == 0

        fs = self._filterset(eco_data, AnonymousUser())
        assert fs.qs.count() == 0

    def test_other_assessment_excluded(self, eco_data, eco_roles):
        other = baker.make("assessment.Assessment")
        fs = filterset.ResultFilterSet(
            data={},
            queryset=models.Result.objects.all(),
            assessment=other,
            request=_request(eco_roles.admin),
        )
        assert fs.qs.count() == 0
