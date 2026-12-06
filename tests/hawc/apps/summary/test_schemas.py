import pytest
from pydantic import ValidationError

from hawc.apps.summary import constants, schemas


@pytest.mark.django_db
class TestVisualDataRequest:
    def test_mock_visual(self, summary_data):
        request = schemas.VisualDataRequest.model_validate(
            {"visual_type": constants.VisualType.PRISMA}
        )
        visual = request.mock_visual(summary_data.assessment)
        assert visual.id is None
        assert visual.assessment == summary_data.assessment
        assert visual.visual_type == constants.VisualType.PRISMA

    @pytest.mark.parametrize("value", [-1, 99, "nope", None])
    def test_invalid(self, value):
        with pytest.raises(ValidationError):
            schemas.VisualDataRequest.model_validate({"visual_type": value})
