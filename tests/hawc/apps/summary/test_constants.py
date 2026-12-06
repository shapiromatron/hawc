import pytest
from pydantic import ValidationError

from hawc.apps.summary import constants


class TestStudyType:
    @pytest.mark.parametrize(
        ("study_type", "expected"),
        [
            (constants.StudyType.BIOASSAY, "bioassay"),
            (constants.StudyType.EPI, "epi"),
            (constants.StudyType.EPI_META, "epi_meta"),
            (constants.StudyType.IN_VITRO, "in_vitro"),
            (constants.StudyType.ECO, "eco"),
        ],
    )
    def test_study_filter_prefix(self, study_type, expected):
        assert study_type.study_filter_prefix() == expected

    def test_study_filter_prefix_other(self):
        with pytest.raises(KeyError):
            constants.StudyType.OTHER.study_filter_prefix()

    @pytest.mark.parametrize(
        ("study_type", "expected"),
        [
            (constants.StudyType.BIOASSAY, "required_animal"),
            (constants.StudyType.EPI, "required_epi"),
            (constants.StudyType.IN_VITRO, "required_invitro"),
        ],
    )
    def test_rob_prefix(self, study_type, expected):
        assert study_type.rob_prefix() == expected

    def test_rob_prefix_unsupported(self):
        with pytest.raises(KeyError):
            constants.StudyType.ECO.rob_prefix()


class TestVisualEvidenceChoices:
    def test_all_visual_types_have_choices(self):
        assert set(constants.VISUAL_EVIDENCE_CHOICES) == set(constants.VisualType)

    @pytest.mark.parametrize(
        ("visual_type", "expected"),
        [
            (constants.VisualType.BIOASSAY_AGGREGATION, constants.StudyType.BIOASSAY),
            (constants.VisualType.DATA_PIVOT_FILE, constants.StudyType.OTHER),
            (constants.VisualType.PRISMA, constants.StudyType.OTHER),
        ],
    )
    def test_get_default_evidence_type(self, visual_type, expected):
        assert constants.get_default_evidence_type(visual_type) == expected

    @pytest.mark.parametrize(
        "visual_type",
        [
            constants.VisualType.DATA_PIVOT_QUERY,
            constants.VisualType.ROB_HEATMAP,
            constants.VisualType.ROB_BARCHART,
        ],
    )
    def test_get_default_evidence_type_multiple(self, visual_type):
        with pytest.raises(ValueError, match="multiple exist"):
            constants.get_default_evidence_type(visual_type)


class TestTableauFilterList:
    def test_valid(self):
        data = [{"field": "Category", "value": "Technology"}]
        parsed = constants.TableauFilterList.model_validate(data)
        assert parsed.root[0].field == "Category"
        assert parsed.root[0].value == "Technology"
        assert constants.TableauFilterList.model_validate([]).root == []

    @pytest.mark.parametrize("data", [{"field": "a", "value": "b"}, [{"field": "a"}]])
    def test_invalid(self, data):
        with pytest.raises(ValidationError):
            constants.TableauFilterList.model_validate(data)
