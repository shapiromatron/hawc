import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from model_bakery import baker

from hawc.apps.mgmt import constants, filterset
from hawc.apps.mgmt.models import Task


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


@pytest.mark.django_db
class TestTaskFilterSet:
    def _filterset(self, mgmt_data, user, data=None):
        return filterset.TaskFilterSet(
            data=data or {},
            queryset=Task.objects.all(),
            assessment=mgmt_data.assessment,
            request=_request(user),
        )

    def _names(self, fs) -> list[tuple[str, int]]:
        return [(task.study.short_citation, task.type) for task in fs.qs]

    def test_all(self, mgmt_data, mgmt_roles):
        fs = self._filterset(mgmt_data, mgmt_roles.team)
        assert fs.qs.count() == 8

    @pytest.mark.parametrize(
        ("study_name", "expected"),
        [("foo", "Foo et al. 2020"), ("BAR", "Bar et al. 2021"), ("al.", None)],
    )
    def test_study_name(self, mgmt_data, mgmt_roles, study_name, expected):
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"study_name": study_name})
        studies = {task.study.short_citation for task in fs.qs}
        assert studies == ({expected} if expected else {"Foo et al. 2020", "Bar et al. 2021"})

    def test_study_name_no_match(self, mgmt_data, mgmt_roles):
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"study_name": "nothing"})
        assert fs.qs.count() == 0

    def test_data_type(self, mgmt_data, mgmt_roles):
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"data_type": "bioassay"})
        assert {task.study for task in fs.qs} == {mgmt_data.study_1}
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"data_type": "epi"})
        assert {task.study for task in fs.qs} == {mgmt_data.study_2}
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"data_type": "in_vitro"})
        assert fs.qs.count() == 0

    def test_type(self, mgmt_data, mgmt_roles):
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"type": constants.TaskType.QA})
        assert {task.type for task in fs.qs} == {constants.TaskType.QA}
        assert fs.qs.count() == 2

    def test_owner(self, mgmt_data, mgmt_roles):
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"owner": mgmt_data.owner.id})
        assert set(fs.qs) == {mgmt_data.tasks.extraction_1, mgmt_data.tasks.prep_2}

    def test_owner_choices_are_the_team(self, mgmt_data, mgmt_roles):
        form = self._filterset(mgmt_data, mgmt_roles.team).form
        owners = set(form.fields["owner"].queryset)
        assert owners == {mgmt_roles.pm, mgmt_roles.team, mgmt_data.owner}

    @pytest.mark.parametrize(
        ("status", "expected_statuses"),
        [
            (constants.TaskStatus.NOT_STARTED, {10}),
            (constants.TaskStatus.STARTED, {20}),
            (constants.TaskStatus.COMPLETED, {30}),
            (constants.TaskStatus.ABANDONED, {40}),
            (990, {10, 20}),  # active
            (995, {30, 40}),  # inactive
        ],
    )
    def test_status(self, mgmt_data, mgmt_roles, status, expected_statuses):
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"status": str(int(status))})
        assert fs.qs.count() > 0
        assert {task.status for task in fs.qs} == expected_statuses

    def test_default_ordering(self, mgmt_data, mgmt_roles):
        # by study citation and then by task type
        names = self._names(self._filterset(mgmt_data, mgmt_roles.team))
        assert names == sorted(names)
        assert names[0][0] == "Bar et al. 2021"

    def test_order_by_citation_descending(self, mgmt_data, mgmt_roles):
        names = self._names(self._filterset(mgmt_data, mgmt_roles.team, {"order_by": "-citation"}))
        assert names[0][0] == "Foo et al. 2020"
        # ties are broken by type
        assert [t for c, t in names if c == "Foo et al. 2020"] == sorted(
            t for c, t in names if c == "Foo et al. 2020"
        )

    def test_order_by_study_created(self, mgmt_data, mgmt_roles):
        names = self._names(
            self._filterset(mgmt_data, mgmt_roles.team, {"order_by": "study_created"})
        )
        assert names[0][0] == "Foo et al. 2020"  # created first

    def test_order_by_due_date(self, mgmt_data, mgmt_roles):
        fs = self._filterset(mgmt_data, mgmt_roles.team, {"order_by": "due_date"})
        assert fs.qs.first() == mgmt_data.tasks.extraction_1

    def test_order_by_due_date_descending_puts_nulls_last(self, mgmt_data, mgmt_roles):
        tasks = list(self._filterset(mgmt_data, mgmt_roles.team, {"order_by": "-due_date"}).qs)
        assert tasks[0] == mgmt_data.tasks.extraction_1
        assert all(task.due_date is None for task in tasks[1:])

    def test_other_assessment_excluded(self, mgmt_data, mgmt_roles):
        other = baker.make("assessment.Assessment")
        fs = filterset.TaskFilterSet(
            data={},
            queryset=Task.objects.filter(study__assessment=other),
            assessment=other,
            request=_request(mgmt_roles.admin),
        )
        assert fs.qs.count() == 0

    def test_filter_search(self, mgmt_data, mgmt_roles):
        fs = self._filterset(mgmt_data, AnonymousUser())
        qs = fs.filter_search(Task.objects.all(), "search", "FOO")
        assert {task.study for task in qs} == {mgmt_data.study_1}


@pytest.mark.django_db
class TestTaskOrderingFilter:
    def test_empty_value_orders_by_study_and_type(self, mgmt_data):
        ordering_filter = filterset.TaskOrderingFilter(
            fields=(("due_date", "due_date"),), initial="due_date"
        )
        qs = ordering_filter.filter(Task.objects.all(), [])
        assert [(t.study_id, t.type) for t in qs] == sorted((t.study_id, t.type) for t in qs)
        assert qs.query.order_by == ("study_id", "type")

    def test_ties_broken_by_study_and_type(self, mgmt_data):
        ordering_filter = filterset.TaskOrderingFilter(
            fields=(("due_date", "due_date"),), initial="due_date"
        )
        qs = ordering_filter.filter(Task.objects.all(), ["due_date"])
        assert qs.query.order_by[-2:] == ("study_id", "type")
