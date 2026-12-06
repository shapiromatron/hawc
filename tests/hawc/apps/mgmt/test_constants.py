from django.db.models import Q

from hawc.apps.mgmt import constants


class TestTaskStatus:
    def test_extra_choices(self):
        choices = constants.TaskStatus.extra_choices()
        assert choices[:2] == [(990, "Active"), (995, "Inactive")]
        assert choices[2:] == list(constants.TaskStatus.choices)

    def test_filter_extra(self):
        assert constants.TaskStatus.filter_extra(990) == Q(status__in=[10, 20])
        assert constants.TaskStatus.filter_extra(995) == Q(status__in=[30, 40])
        assert constants.TaskStatus.filter_extra(20) == Q(status=20)
