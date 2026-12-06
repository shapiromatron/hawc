import pytest
from crispy_forms.utils import render_crispy_form
from django.utils import timezone
from model_bakery import baker

from hawc.apps.common.forms import BaseFormHelper
from hawc.apps.mgmt import constants, forms


@pytest.mark.django_db
class TestTaskForm:
    def test_prefix(self, mgmt_data):
        task = mgmt_data.tasks.extraction_1
        assert forms.TaskForm(instance=task).prefix == f"task-{task.pk}"

    def test_fields(self, mgmt_data):
        form = forms.TaskForm(instance=mgmt_data.tasks.extraction_1)
        assert list(form.fields) == ["owner", "status", "due_date"]
        assert form.fields["due_date"].widget.input_type == "date"

    def test_owner_queryset(self, mgmt_data, mgmt_roles):
        # only project managers and team members may own tasks
        form = forms.TaskForm(instance=mgmt_data.tasks.extraction_1)
        owners = set(form.fields["owner"].queryset)
        assert owners == {mgmt_roles.pm, mgmt_roles.team, mgmt_data.owner}

    def test_valid(self, mgmt_data, mgmt_roles):
        task = mgmt_data.tasks.qa_1
        prefix = f"task-{task.pk}"
        data = {
            f"{prefix}-owner": mgmt_roles.team.id,
            f"{prefix}-status": constants.TaskStatus.STARTED,
            f"{prefix}-due_date": "2030-01-02",
        }
        form = forms.TaskForm(data, instance=task)
        assert form.is_valid(), form.errors
        form.save()
        task.refresh_from_db()
        assert task.owner == mgmt_roles.team
        assert task.status == constants.TaskStatus.STARTED
        assert task.open is True
        assert task.due_date.date().isoformat() == "2030-01-02"

    def test_owner_optional(self, mgmt_data):
        task = mgmt_data.tasks.extraction_1
        prefix = f"task-{task.pk}"
        data = {f"{prefix}-owner": "", f"{prefix}-status": constants.TaskStatus.NOT_STARTED}
        form = forms.TaskForm(data, instance=task)
        assert form.is_valid(), form.errors
        assert form.save().owner is None

    def test_owner_must_be_on_team(self, mgmt_data, mgmt_roles):
        task = mgmt_data.tasks.qa_1
        prefix = f"task-{task.pk}"
        for user in (mgmt_roles.reviewer, mgmt_roles.other, baker.make("myuser.HAWCUser")):
            data = {f"{prefix}-owner": user.id, f"{prefix}-status": constants.TaskStatus.STARTED}
            form = forms.TaskForm(data, instance=task)
            assert not form.is_valid()
            assert "owner" in form.errors

    @pytest.mark.parametrize("status", ["", "999", "abc"])
    def test_invalid_status(self, mgmt_data, status):
        task = mgmt_data.tasks.qa_1
        form = forms.TaskForm({f"task-{task.pk}-status": status}, instance=task)
        assert not form.is_valid()
        assert "status" in form.errors

    def test_initial(self, mgmt_data):
        task = mgmt_data.tasks.extraction_1
        task.due_date = timezone.now()
        form = forms.TaskForm(instance=task)
        assert form.initial["owner"] == mgmt_data.owner.id
        assert form.initial["status"] == constants.TaskStatus.STARTED

    def test_helper(self, mgmt_data):
        form = forms.TaskForm(instance=mgmt_data.tasks.extraction_1)
        helper = form.helper
        assert isinstance(helper, BaseFormHelper)
        assert helper.form_tag is False
        html = render_crispy_form(form)
        assert "row_id_owner_3" in html
        assert "<form" not in html
