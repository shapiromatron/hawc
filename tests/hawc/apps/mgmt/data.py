from datetime import timedelta
from types import SimpleNamespace

from django.utils import timezone
from model_bakery import baker

from hawc.apps.mgmt import constants
from hawc.apps.mgmt.models import Task


def build_mgmt_data(assessment=None) -> SimpleNamespace:
    """Build a project management object graph.

    An assessment with project management, data extraction and risk of bias enabled, which has an
    owner on the team and two studies. Creating studies creates a task of each type for the study;
    this sets a different status for several of the tasks. Not a fixture, so that other apps can
    reuse it.
    """
    assessment = assessment or baker.make("assessment.Assessment")
    owner = baker.make("myuser.HAWCUser", first_name="Task", last_name="Owner")
    assessment.team_members.add(owner)
    study_1 = baker.make(
        "study.Study",
        assessment=assessment,
        short_citation="Foo et al. 2020",
        bioassay=True,
        published=True,
    )
    study_2 = baker.make(
        "study.Study",
        assessment=assessment,
        short_citation="Bar et al. 2021",
        epi=True,
        published=False,
    )

    def get_task(study, task_type) -> Task:
        return Task.objects.get(study=study, type=task_type)

    tasks = SimpleNamespace(
        prep_1=get_task(study_1, constants.TaskType.PREPARATION),
        extraction_1=get_task(study_1, constants.TaskType.EXTRACTION),
        qa_1=get_task(study_1, constants.TaskType.QA),
        rob_1=get_task(study_1, constants.TaskType.ROB),
        prep_2=get_task(study_2, constants.TaskType.PREPARATION),
        extraction_2=get_task(study_2, constants.TaskType.EXTRACTION),
        qa_2=get_task(study_2, constants.TaskType.QA),
        rob_2=get_task(study_2, constants.TaskType.ROB),
    )
    # study 1: prepared, being extracted by the owner, and overdue
    tasks.prep_1.status = constants.TaskStatus.COMPLETED
    tasks.prep_1.save()
    tasks.extraction_1.status = constants.TaskStatus.STARTED
    tasks.extraction_1.owner = owner
    tasks.extraction_1.due_date = timezone.now() - timedelta(days=1)
    tasks.extraction_1.save()
    # study 2: being prepared by the owner, and abandoned study evaluation
    tasks.prep_2.status = constants.TaskStatus.STARTED
    tasks.prep_2.owner = owner
    tasks.prep_2.save()
    tasks.rob_2.status = constants.TaskStatus.ABANDONED
    tasks.rob_2.save()

    return SimpleNamespace(
        assessment=assessment,
        owner=owner,
        study_1=study_1,
        study_2=study_2,
        tasks=tasks,
    )
