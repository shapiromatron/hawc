import re

import pandas as pd
import pytest

from hawc.apps.mgmt import constants, exports
from hawc.apps.mgmt.models import Task


def _qs(assessment):
    return (
        Task.objects.get_qs(assessment)
        .select_related("study", "owner")
        .order_by("study_id", "type", "id")
    )


@pytest.mark.django_db
class TestTaskExporter:
    def test_columns(self, mgmt_data):
        df = exports.TaskExporter.flat_export(_qs(mgmt_data.assessment), filename="tasks").df
        assert len(df) == 8
        assert {c.split("-")[0] for c in df.columns} == {"study", "task"}
        assert {
            "task-id",
            "task-owner_id",
            "task-owner_email",
            "task-type",
            "task-type_display",
            "task-status",
            "task-status_display",
            "task-open",
            "task-due_date",
            "task-started",
            "task-completed",
        } <= set(df.columns)
        assert "study-short_citation" in df.columns

    def test_values(self, mgmt_data):
        df = exports.TaskExporter.flat_export(_qs(mgmt_data.assessment), filename="tasks").df
        rows = {row["task-id"]: row for row in df.to_dict("records")}

        row = rows[mgmt_data.tasks.extraction_1.id]
        assert row["study-id"] == mgmt_data.study_1.id
        assert row["study-short_citation"] == "Foo et al. 2020"
        assert row["task-owner_id"] == mgmt_data.owner.id
        assert row["task-owner_email"] == mgmt_data.owner.email
        assert row["task-type"] == constants.TaskType.EXTRACTION
        assert row["task-type_display"] == "Data Extraction"
        assert row["task-status"] == constants.TaskStatus.STARTED
        assert row["task-status_display"] == "Started"
        assert row["task-open"] is True

    def test_datetimes_formatted(self, mgmt_data):
        df = exports.TaskExporter.flat_export(_qs(mgmt_data.assessment), filename="tasks").df
        rows = {row["task-id"]: row for row in df.to_dict("records")}
        # timestamps use the default time zone, with a UTC offset
        pattern = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}[+-]\d{4}"
        extraction = rows[mgmt_data.tasks.extraction_1.id]
        assert re.fullmatch(pattern, extraction["task-started"])
        assert re.fullmatch(pattern, extraction["task-due_date"])
        # tasks which haven't been started have no timestamps
        qa = rows[mgmt_data.tasks.qa_1.id]
        assert pd.isna(qa["task-started"])
        assert pd.isna(qa["task-completed"])

    def test_no_timestamps(self, mgmt_data):
        # when no task has a timestamp, columns are not converted
        Task.objects.filter(study__assessment=mgmt_data.assessment).update(
            due_date=None, started=None, completed=None
        )
        df = exports.TaskExporter.flat_export(_qs(mgmt_data.assessment), filename="tasks").df
        assert df["task-due_date"].isnull().all()
        assert df["task-started"].isnull().all()

    def test_unassigned_tasks(self, mgmt_data):
        df = exports.TaskExporter.flat_export(_qs(mgmt_data.assessment), filename="tasks").df
        rows = {row["task-id"]: row for row in df.to_dict("records")}
        qa = rows[mgmt_data.tasks.qa_1.id]
        assert qa["task-owner_email"] is None

    def test_empty(self, mgmt_data):
        df = exports.TaskExporter.flat_export(Task.objects.none(), filename="tasks").df
        assert df.empty
