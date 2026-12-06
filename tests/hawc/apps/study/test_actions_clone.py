from dataclasses import dataclass

import pytest
from django.core.files.base import ContentFile

from hawc.apps.animal.models import EndpointGroup, Experiment
from hawc.apps.assessment.models import Assessment
from hawc.apps.epiv2.models import DataExtraction, Design
from hawc.apps.riskofbias.actions import clone_approach
from hawc.apps.riskofbias.models import RiskOfBiasScore, RiskOfBiasScoreOverrideObject
from hawc.apps.study.actions.clone import (
    CloneRobCopyMode,
    CloneStudySettings,
    _clone_animal_bioassay,
    _clone_epiv2,
    _clone_study,
    sort_animal_groups,
)
from hawc.apps.study.models import Attachment, Study

from ..epiv2.data import build_epiv2_data
from ..test_utils import get_user


@pytest.mark.django_db
class TestDeepClone:
    def test_deep_clone(self, db_keys):
        user = get_user("pm")
        # test study, animal, and epiv2 clone
        src_study = Study.objects.get(id=db_keys.study_working)
        Attachment.objects.create(study=src_study, attachment=ContentFile("test", name="z.txt"))
        assert src_study.attachments.count() == 1
        assert src_study.experiments.count() == 1
        build_epiv2_data(study=src_study)
        assert src_study.designs.count() == 1

        # create a new destination assessment
        dst_assessment = Assessment.objects.create(name="z", version="y", year=2000)
        dst_assessment.project_manager.set([user])

        # check study clone
        assert Study.objects.filter(assessment=dst_assessment).count() == 0
        clone_map, dst_study = _clone_study(src_study, dst_assessment)
        assert Study.objects.filter(assessment=dst_assessment).count() == 1

        # check animal clone
        assert Experiment.objects.filter(study__assessment=dst_assessment).count() == 0
        clone_map = _clone_animal_bioassay(src_study, dst_study)
        keys = "experiment animalgroup dosingregime dosegroup endpoint endpointgroup"
        for key in keys.split(" "):
            assert key in clone_map and len(clone_map[key]) > 0
        assert Experiment.objects.filter(study__assessment=dst_assessment).count() == 1

        # check epiv2 clone
        assert Design.objects.filter(study__assessment=dst_assessment).count() == 0
        clone_map = _clone_epiv2(src_study, dst_study)
        for key in [
            "design",
            "chemical",
            "exposure",
            "exposurelevel",
            "outcome",
            "adjustmentfactor",
            "dataextraction",
        ]:
            assert key in clone_map and len(clone_map[key]) > 0
        assert Design.objects.filter(study__assessment=dst_assessment).count() == 1

        # delete our new assessment, which deletes all our clones
        dst_assessment.delete()

        # confirm we have all the data on our src assessment
        assert src_study.attachments.count() == 1
        assert src_study.experiments.count() == 1
        assert src_study.designs.count() == 1
        assert EndpointGroup.objects.filter(
            endpoint__animal_group__experiment__study=src_study
        ).exists()
        assert DataExtraction.objects.filter(design__study=src_study).exists()
        return

    def test_clone_validation(self, db_keys):
        src_study_id = 7
        with pytest.raises(ValueError, match="Cannot include RoB without a RoB mapping"):
            CloneStudySettings(
                study={src_study_id},
                study_bioassay={src_study_id},
                study_rob={src_study_id},
                study_epi=set(),
                include_rob=False,
                copy_mode=CloneRobCopyMode.final_to_final,
                metric_map={},
            )
        with pytest.raises(ValueError, match="Cannot include RoB without a study selected for RoB"):
            CloneStudySettings(
                study={src_study_id},
                study_bioassay={src_study_id},
                study_rob=set(),
                study_epi=set(),
                include_rob=True,
                copy_mode=CloneRobCopyMode.final_to_final,
                metric_map={},
            )

    def test_deep_clone_study_evaluation(self, db_keys):
        user = get_user("pm")
        # test study evaluation
        src_study_id = 7
        src_study = Study.objects.get(id=src_study_id)

        assert src_study.riskofbiases.filter(active=True, final=True).exists()
        qs = RiskOfBiasScore.objects.filter(is_default=False, riskofbias__study=src_study)
        assert qs.exists()
        qs = RiskOfBiasScoreOverrideObject.objects.filter(score__riskofbias__study=src_study)
        assert qs.exists()

        # create a new destination assessment
        dst_assessment = Assessment.objects.create(name="z", version="y", year=2000)
        dst_assessment.project_manager.set([user])
        src_dst = clone_approach(dst_assessment, src_study.assessment, user_id=user.id)
        metric_map = {v: k for k, v in src_dst.items()}
        clone_request = CloneStudySettings(
            study={src_study_id},
            study_bioassay={src_study_id},
            study_rob={src_study_id},
            study_epi=set(),
            include_rob=True,
            copy_mode=CloneRobCopyMode.final_to_final,
            metric_map=metric_map,
        )
        study_map = clone_request.clone(
            user,
            {"assessment": dst_assessment, "studies": Study.objects.filter(id=src_study_id)},
        )

        dst_study, dst_mapping = study_map[src_study]
        assert isinstance(dst_study, Study)
        for key in ["riskofbias", "riskofbiasscore", "riskofbiasscoreoverrideobject"]:
            assert key in dst_mapping["riskofbias"] and len(dst_mapping["riskofbias"][key]) > 0

        # delete our new assessment, which deletes all our clones
        dst_assessment.delete()

        # confirm we have all the data on our src assessment
        assert src_study.riskofbiases.filter(active=True, final=True).exists()
        qs = RiskOfBiasScore.objects.filter(is_default=False, riskofbias__study=src_study)
        assert qs.exists()
        qs = RiskOfBiasScoreOverrideObject.objects.filter(score__riskofbias__study=src_study)
        assert qs.exists()


def test_sort_animal_groups():

    @dataclass
    class Node:
        id: int
        parents: list[int]  # zero or more parent IDs

    # Intentionally scrambled so children appear before parents.
    objs = [
        Node(id=4, parents=[2]),
        Node(id=2, parents=[1]),
        Node(id=3, parents=[1]),
        Node(id=1, parents=[]),
        Node(id=6, parents=[5]),
        Node(id=5, parents=[]),
        Node(id=7, parents=[999]),  # parent not in set -> ignored
        Node(id=8, parents=[1, 5]),  # multiple parents (DAG node)
    ]

    out = sort_animal_groups(objs, get_parent_ids=lambda n: n.parents)
    pos = {o.id: i for i, o in enumerate(out)}

    # Every in-set parent must appear before its child.
    for o in out:
        for parent_id in o.parents:
            if parent_id in pos:
                assert pos[parent_id] < pos[o.id]

    # Same objects, no duplicates/drops.
    assert {o.id for o in out} == {o.id for o in objs}
    assert len(out) == len(objs)
