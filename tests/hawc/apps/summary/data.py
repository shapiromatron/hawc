import io
import json
import os
from types import SimpleNamespace

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from model_bakery import baker
from PIL import Image

from hawc.apps.eco.models import NestedTerm
from hawc.apps.lit.models import ReferenceFilterTag
from hawc.apps.summary import constants, models

from ..bmd.data import build_bmd_data


def build_summary_data(assessment=None) -> SimpleNamespace:
    """Build a small object graph used by summary tables and visuals.

    A published bioassay study (with endpoints and dose units), a final risk of bias review with a
    single score, a literature search with a tagged reference, and a generic summary table. Not a
    fixture, so that other helpers can reuse it.
    """
    assessment = assessment or baker.make("assessment.Assessment", name="Assessment A")
    bioassay = build_bmd_data(assessment)
    assessment = bioassay.assessment
    study = bioassay.study

    domain = baker.make("riskofbias.RiskOfBiasDomain", assessment=assessment, name="Domain 1")
    metric = baker.make(
        "riskofbias.RiskOfBiasMetric",
        domain=domain,
        name="Metric 1",
        responses=1,  # high/low risk of bias
        required_animal=True,
        required_epi=True,
        required_invitro=True,
    )
    author = baker.make("myuser.HAWCUser")
    riskofbias = baker.make(
        "riskofbias.RiskOfBias", study=study, author=author, final=True, active=True
    )
    score = baker.make(
        "riskofbias.RiskOfBiasScore",
        riskofbias=riskofbias,
        metric=metric,
        score=17,  # definitely low risk of bias
        is_default=True,
        notes="Notes",
    )

    search = baker.make(
        "lit.Search", assessment=assessment, search_type="m", source=0, title="Search 1", slug="s1"
    )
    root = ReferenceFilterTag.get_assessment_root(assessment.id)
    tag = root.add_child(name="Tag 1")
    reference = baker.make("lit.Reference", assessment=assessment, title="Reference 1")
    reference.searches.add(search)
    reference.tags.add(tag)

    default_content = models.SummaryTable.build_default(
        assessment.id, constants.TableType.GENERIC
    ).content
    table = baker.make(
        "summary.SummaryTable",
        assessment=assessment,
        title="Table 1",
        slug="table-1",
        table_type=constants.TableType.GENERIC,
        content=default_content,
        published=True,
    )
    return SimpleNamespace(
        assessment=assessment,
        bioassay=bioassay,
        study=study,
        domain=domain,
        metric=metric,
        riskofbias=riskofbias,
        score=score,
        search=search,
        tag=tag,
        reference=reference,
        table=table,
    )


PLOTLY_SETTINGS = {"data": [{"type": "scatter", "x": [1, 2], "y": [3, 4]}], "layout": {}}


def build_dataset(assessment, published: bool = True, content: str = "a,b\n1,2\n3,4\n"):
    """Build a dataset with a single csv revision, written to the (possibly test) storage."""
    dataset = baker.make("assessment.Dataset", assessment=assessment, published=published)
    baker.make(
        "assessment.DatasetRevision",
        dataset=dataset,
        version=1,
        data=ContentFile(content.encode(), name="data.csv"),
        metadata={"extension": ".csv", "filename": "data.csv"},
    )
    return dataset


def build_visual(summary_data, visual_type: constants.VisualType, **kw) -> models.Visual:
    """Build a valid, saved visual of a given type; values in `kw` override defaults."""
    assessment = summary_data.assessment
    bioassay = summary_data.bioassay
    visual_type = constants.VisualType(visual_type)
    name = visual_type.name.lower().replace("_", "-")
    values = dict(
        assessment=assessment,
        visual_type=visual_type,
        evidence_type=constants.StudyType.OTHER,
        title=name,
        slug=name,
        published=True,
        settings={},
        prefilters={},
    )
    match visual_type:
        case constants.VisualType.BIOASSAY_AGGREGATION | constants.VisualType.BIOASSAY_CROSSVIEW:
            values.update(
                evidence_type=constants.StudyType.BIOASSAY, dose_units=bioassay.dose_units
            )
        case constants.VisualType.ROB_HEATMAP | constants.VisualType.ROB_BARCHART:
            values.update(
                evidence_type=constants.StudyType.BIOASSAY,
                settings={"included_metrics": [summary_data.metric.id]},
            )
        case constants.VisualType.LITERATURE_TAGTREE:
            values.update(settings={"root_node": summary_data.tag.get_parent().id})
        case constants.VisualType.PLOTLY:
            values.update(settings=PLOTLY_SETTINGS)
        case constants.VisualType.DATA_PIVOT_QUERY:
            values.update(
                evidence_type=constants.StudyType.BIOASSAY,
                prefilters={
                    "prefilters": {},
                    "export_style": constants.ExportStyle.EXPORT_GROUP,
                    "preferred_units": [],
                },
            )
        case constants.VisualType.DATA_PIVOT_FILE:
            values.update(dataset=build_dataset(assessment))
    values.update(kw)
    visual = baker.make("summary.Visual", **values)
    if visual_type == constants.VisualType.BIOASSAY_AGGREGATION:
        visual.endpoints.add(bioassay.continuous, bioassay.dichotomous)
    return visual


def build_eco_data(assessment) -> SimpleNamespace:
    """Build a minimal ecology study with a design and a result."""
    study = baker.make("study.Study", assessment=assessment, eco=True, published=True)
    design = baker.make("eco.Design", study=study)
    term = NestedTerm.add_root(name="Term")
    cause = baker.make("eco.Cause", study=study, term=term)
    effect = baker.make("eco.Effect", study=study, term=term)
    result = baker.make(
        "eco.Result", design=design, cause=cause, effect=effect, relationship_direction=0
    )
    return SimpleNamespace(study=study, design=design, result=result)


def build_image(size: int = 200, name: str = "image.png") -> SimpleUploadedFile:
    """Build a png; random noise doesn't compress, so the dimensions control the file size."""
    buffer = io.BytesIO()
    Image.frombytes("RGB", (size, size), os.urandom(size * size * 3)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def visual_post_data(summary_data, visual_type: constants.VisualType, **kw) -> dict:
    """Valid form post data to create a visual of a given type; values in `kw` override defaults."""
    name = constants.VisualType(visual_type).name.lower().replace("_", "-")
    data = dict(title=f"New {name}", slug=f"new-{name}", caption="", published=True)
    bioassay = summary_data.bioassay
    match visual_type:
        case constants.VisualType.BIOASSAY_AGGREGATION:
            data.update(
                dose_units=bioassay.dose_units.id,
                endpoints=[bioassay.continuous.id, bioassay.dichotomous.id],
            )
        case constants.VisualType.BIOASSAY_CROSSVIEW:
            data.update(
                dose_units=bioassay.dose_units.id,
                settings=json.dumps({"a": 1}),
                **{"prefilters-published_only": "on"},
            )
        case constants.VisualType.ROB_HEATMAP | constants.VisualType.ROB_BARCHART:
            data.update(
                settings=json.dumps({"included_metrics": [summary_data.metric.id]}),
                **{"prefilters-published_only": "on"},
            )
        case constants.VisualType.LITERATURE_TAGTREE:
            data.update(
                root_node=summary_data.tag.get_parent().id,
                required_tags=[],
                pruned_tags=[],
                width=1000,
                height=600,
            )
        case constants.VisualType.EXTERNAL_SITE:
            data.update(
                external_url="https://public.tableau.com/views/Example/Overview",
                filters="[]",
            )
        case constants.VisualType.EXPLORE_HEATMAP | constants.VisualType.PRISMA:
            data.update(settings=json.dumps({"a": 1}))
        case constants.VisualType.PLOTLY:
            data.update(settings=json.dumps(PLOTLY_SETTINGS))
        case constants.VisualType.IMAGE:
            data.update(image=build_image(), **{"settings-alt_text": "Alt text"})
        case constants.VisualType.DATA_PIVOT_QUERY:
            data.update(
                export_style=constants.ExportStyle.EXPORT_GROUP,
                preferred_units="",
                settings="",
                **{"prefilters-published_only": "on"},
            )
        case constants.VisualType.DATA_PIVOT_FILE:
            data.update(dataset=build_dataset(summary_data.assessment).id, settings="")
    data.update(kw)
    return data
