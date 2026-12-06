import pytest
from model_bakery import baker

from hawc.apps.summary.constants import StudyType, VisualType


@pytest.fixture
def plotly_visual(db):
    """A published plotly visual in the public (final) assessment of the fixture database."""
    return baker.make(
        "summary.Visual",
        assessment_id=2,
        title="Example plotly",
        slug="example-plotly",
        visual_type=VisualType.PLOTLY,
        evidence_type=StudyType.OTHER,
        published=True,
        settings={},
    )
