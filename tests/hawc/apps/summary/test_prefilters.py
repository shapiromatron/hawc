from types import SimpleNamespace

import pytest
from django import forms
from model_bakery import baker

from hawc.apps.animal.models import Endpoint
from hawc.apps.assessment.constants import EpiVersion
from hawc.apps.summary import prefilters
from hawc.apps.summary.constants import StudyType, VisualType
from hawc.apps.summary.prefilters import (
    animal,
    base,
    eco,
    epi,
    epimeta,
    epiv2,
    invitro,
)

from ..bmd.data import build_bmd_data
from ..epi.data import build_epi_data
from ..epimeta.data import build_epimeta_data
from ..invitro.data import build_invitro_data
from .data import build_eco_data


def prepare(cls, assessment, **data):
    """Build a prefilter the way visuals do; returns the filterset and its form."""
    fs = cls(data=data, assessment=assessment)
    form = fs.form
    fs.set_passthrough_options(form)
    return fs, form


def run(cls, assessment, **data) -> set[int]:
    """Return the ids of objects selected by the prefilter."""
    fs, form = prepare(cls, assessment, **data)
    assert form.is_valid(), form.errors
    return set(fs.qs.values_list("pk", flat=True))


def missing(values: list) -> list:
    """A value for the same filter which doesn't match any object."""
    return [-1 if isinstance(values[0], int) else "unknown"]


class SamplePrefilter(base.PrefilterBaseFilterSet):
    class Meta:
        model = Endpoint
        fields = []


class TestPrefilterBase:
    def test_form_helper(self):
        helper = base.PrefilterForm().helper
        assert helper.form_tag is False

    def test_not_implemented(self):
        fs = SamplePrefilter(data={})
        with pytest.raises(NotImplementedError):
            fs.set_passthrough_options(forms.Form())
        with pytest.raises(NotImplementedError):
            fs.set_form_options(forms.Form())

    def test_noop(self):
        assert SamplePrefilter(data={}).noop("queryset", "name", True) == "queryset"

    def test_passthrough_choices(self):
        form = forms.Form()
        form.data = {"a": [1, "b"]}
        form.fields["a"] = forms.MultipleChoiceField()
        form.fields["c"] = forms.MultipleChoiceField()
        SamplePrefilter(data={})._set_passthrough_choices(form, ["a", "c"])
        assert form.fields["a"].choices == [(1, 1), ("b", "b")]
        assert form.fields["c"].choices == []


@pytest.mark.django_db
class TestGetPrefilterCls:
    @pytest.mark.parametrize(
        ("visual_type", "study_type", "expected"),
        [
            (None, StudyType.BIOASSAY, animal.BioassayEndpointPrefilter),
            (None, StudyType.EPI_META, epimeta.EpiMetaResultPrefilter),
            (None, StudyType.IN_VITRO, invitro.InvitroOutcomePrefilter),
            (None, StudyType.ECO, eco.EcoResultPrefilter),
            (VisualType.BIOASSAY_CROSSVIEW, StudyType.BIOASSAY, animal.BioassayEndpointPrefilter),
            (VisualType.ROB_HEATMAP, StudyType.BIOASSAY, animal.BioassayStudyPrefilter),
            (VisualType.ROB_BARCHART, StudyType.IN_VITRO, invitro.InvitroStudyPrefilter),
        ],
    )
    def test_mapping(self, summary_data, visual_type, study_type, expected):
        cls = prefilters.get_prefilter_cls(visual_type, study_type, summary_data.assessment)
        assert cls is expected

    @pytest.mark.parametrize(
        ("version", "visual_type", "expected"),
        [
            (EpiVersion.V1, None, epi.EpiV1ResultPrefilter),
            (EpiVersion.V1, VisualType.ROB_HEATMAP, epi.EpiV1StudyPrefilter),
            (EpiVersion.V2, None, epiv2.EpiV2ResultPrefilter),
            (EpiVersion.V2, VisualType.ROB_BARCHART, epiv2.EpiV2StudyPrefilter),
        ],
    )
    def test_epi_versions(self, summary_data, version, visual_type, expected):
        summary_data.assessment.epi_version = version
        cls = prefilters.get_prefilter_cls(visual_type, StudyType.EPI, summary_data.assessment)
        assert cls is expected

    def test_unknown(self, summary_data):
        with pytest.raises(ValueError):
            prefilters.get_prefilter_cls(None, 99, summary_data.assessment)
        with pytest.raises(KeyError):
            prefilters.get_prefilter_cls(None, StudyType.OTHER, summary_data.assessment)
        with pytest.raises(KeyError):
            prefilters.get_prefilter_cls(
                VisualType.PRISMA, StudyType.BIOASSAY, summary_data.assessment
            )


# BIOASSAY
@pytest.fixture
def bioassay(summary_data):
    """Two bioassay studies in the assessment (the second is unpublished); and another assessment."""
    first = summary_data.bioassay
    second = build_bmd_data(summary_data.assessment)
    second.study.published = False
    second.study.save()

    for side, label, experiment_type in ((first, "a", "Ac"), (second, "b", "Ch")):
        side.experiment.type = experiment_type
        side.experiment.save()
        side.tag = baker.make("assessment.EffectTag", name=f"tag-{label}", slug=f"tag-{label}")
        side.endpoints = list(Endpoint.objects.filter(animal_group=side.animal_group))
        for endpoint in side.endpoints:
            endpoint.system = f"system-{label}"
            endpoint.organ = f"organ-{label}"
            endpoint.effect = f"effect-{label}"
            endpoint.effect_subtype = f"subtype-{label}"
            endpoint.save()
            endpoint.effects.add(side.tag)
        side.endpoint_ids = {e.id for e in side.endpoints}
    return SimpleNamespace(first=first, second=second, other=build_bmd_data())


BIOASSAY_FILTERS = [
    ("studies", lambda side: [side.study.id]),
    ("experiment_types", lambda side: [side.experiment.type]),
    ("systems", lambda side: [side.endpoints[0].system]),
    ("organs", lambda side: [side.endpoints[0].organ]),
    ("effects", lambda side: [side.endpoints[0].effect]),
    ("effect_subtypes", lambda side: [side.endpoints[0].effect_subtype]),
    ("effect_tags", lambda side: [side.tag.id]),
]


@pytest.mark.django_db
class TestBioassayEndpointPrefilter:
    cls = animal.BioassayEndpointPrefilter
    CHOICES = ()

    def test_assessment(self, bioassay):
        selected = run(self.cls, bioassay.first.assessment)
        assert selected == bioassay.first.endpoint_ids | bioassay.second.endpoint_ids

    def test_published_only(self, bioassay):
        assert run(self.cls, bioassay.first.assessment, published_only=True) == (
            bioassay.first.endpoint_ids
        )
        assert run(self.cls, bioassay.first.assessment, published_only=False) == (
            bioassay.first.endpoint_ids | bioassay.second.endpoint_ids
        )

    @pytest.mark.parametrize(("field", "getter"), BIOASSAY_FILTERS)
    def test_filters(self, bioassay, field, getter):
        assessment = bioassay.first.assessment
        for side in (bioassay.first, bioassay.second):
            assert run(self.cls, assessment, **{field: getter(side)}) == side.endpoint_ids
        assert run(self.cls, assessment, **{field: missing(getter(side))}) == set()

    def test_checkboxes_ignored(self, bioassay):
        data = {"cb_studies": True, "cb_systems": True, "cb_organs": True, "cb_effects": True}
        selected = run(self.cls, bioassay.first.assessment, **data)
        assert selected == bioassay.first.endpoint_ids | bioassay.second.endpoint_ids

    def test_set_form_options(self, bioassay):
        fs = self.cls(data=None, assessment=bioassay.first.assessment)
        form = fs.form
        fs.set_form_options(form)
        fields = form.fields
        assert {c[0] for c in fields["studies"].choices} == {
            bioassay.first.study.id,
            bioassay.second.study.id,
        }
        assert {c[0] for c in fields["experiment_types"].choices} == {"Ac", "Ch"}
        assert {c[0] for c in fields["systems"].choices} == {"system-a", "system-b"}
        assert {c[0] for c in fields["organs"].choices} == {"organ-a", "organ-b"}
        assert {c[0] for c in fields["effects"].choices} == {"effect-a", "effect-b"}
        assert {c[0] for c in fields["effect_subtypes"].choices} == {"subtype-a", "subtype-b"}
        assert {c[1] for c in fields["effect_tags"].choices} == {"tag-a", "tag-b"}


@pytest.mark.django_db
class TestBioassayStudyPrefilter:
    cls = animal.BioassayStudyPrefilter

    def test_assessment(self, bioassay):
        selected = run(self.cls, bioassay.first.assessment)
        assert selected == {bioassay.first.study.id, bioassay.second.study.id}

    def test_only_bioassay(self, bioassay):
        baker.make("study.Study", assessment=bioassay.first.assessment, in_vitro=True)
        selected = run(self.cls, bioassay.first.assessment)
        assert selected == {bioassay.first.study.id, bioassay.second.study.id}

    def test_published_only(self, bioassay):
        selected = run(self.cls, bioassay.first.assessment, published_only=True)
        assert selected == {bioassay.first.study.id}

    @pytest.mark.parametrize(("field", "getter"), BIOASSAY_FILTERS)
    def test_filters(self, bioassay, field, getter):
        assessment = bioassay.first.assessment
        for side in (bioassay.first, bioassay.second):
            assert run(self.cls, assessment, **{field: getter(side)}) == {side.study.id}
        assert run(self.cls, assessment, **{field: missing(getter(side))}) == set()

    def test_set_form_options(self, bioassay):
        fs = self.cls(data=None, assessment=bioassay.first.assessment)
        form = fs.form
        fs.set_form_options(form)
        fields = form.fields
        assert {c[0] for c in fields["studies"].choices} == {
            bioassay.first.study.id,
            bioassay.second.study.id,
        }
        assert {c[0] for c in fields["experiment_types"].choices} == {"Ac", "Ch"}
        assert {c[0] for c in fields["systems"].choices} == {"system-a", "system-b"}
        assert {c[0] for c in fields["organs"].choices} == {"organ-a", "organ-b"}
        assert {c[0] for c in fields["effects"].choices} == {"effect-a", "effect-b"}
        assert {c[0] for c in fields["effect_subtypes"].choices} == {"subtype-a", "subtype-b"}
        assert {c[1] for c in fields["effect_tags"].choices} == {"tag-a", "tag-b"}


# EPI V1
@pytest.fixture
def epi_v1(summary_data):
    """Two epidemiology studies in the assessment (the second is unpublished)."""
    assessment = summary_data.assessment
    assessment.epi_version = EpiVersion.V1
    assessment.save()
    first = build_epi_data(assessment)
    study = baker.make("study.Study", assessment=assessment, epi=True, published=False)
    population = baker.make("epi.StudyPopulation", study=study)
    outcome = baker.make(
        "epi.Outcome",
        assessment=assessment,
        study_population=population,
        system="Renal",
        effect="Kidney function",
    )
    tag = baker.make("assessment.EffectTag", name="tag-b", slug="tag-b")
    outcome.effects.add(tag)
    first.outcome.effects.add(first.effect_tag)
    second = SimpleNamespace(study=study, outcome=outcome, effect_tag=tag)
    return SimpleNamespace(first=first, second=second, assessment=assessment)


EPI_V1_FILTERS = [
    ("studies", lambda side: [side.study.id]),
    ("systems", lambda side: [side.outcome.system]),
    ("effects", lambda side: [side.outcome.effect]),
    ("effect_tags", lambda side: [side.effect_tag.id]),
]


@pytest.mark.django_db
class TestEpiV1ResultPrefilter:
    cls = epi.EpiV1ResultPrefilter

    def test_assessment(self, epi_v1):
        other = baker.make("study.Study", epi=True)
        baker.make("epi.Outcome", assessment=other.assessment, study_population__study=other)
        selected = run(self.cls, epi_v1.assessment)
        assert selected == {epi_v1.first.outcome.id, epi_v1.second.outcome.id}

    def test_published_only(self, epi_v1):
        selected = run(self.cls, epi_v1.assessment, published_only=True)
        assert selected == {epi_v1.first.outcome.id}

    @pytest.mark.parametrize(("field", "getter"), EPI_V1_FILTERS)
    def test_filters(self, epi_v1, field, getter):
        for side in (epi_v1.first, epi_v1.second):
            selected = run(self.cls, epi_v1.assessment, **{field: getter(side)})
            assert selected == {side.outcome.id}
        assert run(self.cls, epi_v1.assessment, **{field: missing(getter(side))}) == set()

    def test_set_form_options(self, epi_v1):
        fs = self.cls(data=None, assessment=epi_v1.assessment)
        form = fs.form
        fs.set_form_options(form)
        assert {c[0] for c in form.fields["studies"].choices} == {
            epi_v1.first.study.id,
            epi_v1.second.study.id,
        }
        assert {c[0] for c in form.fields["systems"].choices} == {"Cardiovascular", "Renal"}
        assert {c[0] for c in form.fields["effects"].choices} == {
            "Blood pressure",
            "Kidney function",
        }
        assert {c[1] for c in form.fields["effect_tags"].choices} == {"Tag 1", "tag-b"}


@pytest.mark.django_db
class TestEpiV1StudyPrefilter:
    cls = epi.EpiV1StudyPrefilter

    def test_assessment(self, epi_v1):
        baker.make("study.Study", assessment=epi_v1.assessment, bioassay=True)
        selected = run(self.cls, epi_v1.assessment)
        assert selected == {epi_v1.first.study.id, epi_v1.second.study.id}

    def test_published_only(self, epi_v1):
        selected = run(self.cls, epi_v1.assessment, published_only=True)
        assert selected == {epi_v1.first.study.id}

    @pytest.mark.parametrize(("field", "getter"), EPI_V1_FILTERS)
    def test_filters(self, epi_v1, field, getter):
        # filters join through study populations and outcomes
        selected_first = run(self.cls, epi_v1.assessment, **{field: getter(epi_v1.first)})
        assert selected_first == {epi_v1.first.study.id}
        selected_second = run(self.cls, epi_v1.assessment, **{field: getter(epi_v1.second)})
        assert selected_second == {epi_v1.second.study.id}

    def test_set_form_options(self, epi_v1):
        fs = self.cls(data=None, assessment=epi_v1.assessment)
        form = fs.form
        fs.set_form_options(form)
        assert {c[0] for c in form.fields["studies"].choices} == {
            epi_v1.first.study.id,
            epi_v1.second.study.id,
        }
        assert {c[0] for c in form.fields["systems"].choices} == {"Cardiovascular", "Renal"}
        assert {c[0] for c in form.fields["effects"].choices} == {
            "Blood pressure",
            "Kidney function",
        }


# EPI V2
@pytest.fixture
def epi_v2(summary_data):
    """Two epidemiology v2 studies in the assessment (the second is unpublished)."""
    assessment = summary_data.assessment
    assessment.epi_version = EpiVersion.V2
    assessment.save()
    studies = [
        baker.make("study.Study", assessment=assessment, epi=True, published=published)
        for published in (True, False)
    ]
    extractions = [
        baker.make("epiv2.DataExtraction", design__study=study, design__summary="x")
        for study in studies
    ]
    return SimpleNamespace(assessment=assessment, studies=studies, extractions=extractions)


@pytest.mark.django_db
class TestEpiV2ResultPrefilter:
    cls = epiv2.EpiV2ResultPrefilter

    def test_assessment(self, epi_v2):
        baker.make("epiv2.DataExtraction")
        selected = run(self.cls, epi_v2.assessment)
        assert {e.id for e in epi_v2.extractions} <= selected
        assert len(selected) >= 2
        assert all(
            epiv2_obj.design.study.assessment_id == epi_v2.assessment.id
            for epiv2_obj in self.cls.Meta.model.objects.filter(pk__in=selected)
        )

    def test_published_only(self, epi_v2):
        all_ids = run(self.cls, epi_v2.assessment)
        published = run(self.cls, epi_v2.assessment, published_only=True)
        assert epi_v2.extractions[0].id in published
        assert epi_v2.extractions[1].id not in published
        assert epi_v2.extractions[1].id in all_ids

    def test_studies(self, epi_v2):
        for study, extraction in zip(epi_v2.studies, epi_v2.extractions, strict=True):
            selected = run(self.cls, epi_v2.assessment, studies=[study.id])
            assert extraction.id in selected
            others = [e.id for e in epi_v2.extractions if e != extraction]
            assert not set(others) & selected

    def test_set_form_options(self, epi_v2):
        fs = self.cls(data=None, assessment=epi_v2.assessment)
        form = fs.form
        fs.set_form_options(form)
        assert {c[0] for c in form.fields["studies"].choices} == {s.id for s in epi_v2.studies}


@pytest.mark.django_db
class TestEpiV2StudyPrefilter:
    cls = epiv2.EpiV2StudyPrefilter

    def test_assessment(self, epi_v2):
        baker.make("study.Study", assessment=epi_v2.assessment, bioassay=True)
        assert run(self.cls, epi_v2.assessment) == {s.id for s in epi_v2.studies}

    def test_published_only(self, epi_v2):
        selected = run(self.cls, epi_v2.assessment, published_only=True)
        assert selected == {epi_v2.studies[0].id}

    def test_studies(self, epi_v2):
        for study in epi_v2.studies:
            assert run(self.cls, epi_v2.assessment, studies=[study.id]) == {study.id}

    def test_set_form_options(self, epi_v2):
        fs = self.cls(data=None, assessment=epi_v2.assessment)
        form = fs.form
        fs.set_form_options(form)
        assert {c[0] for c in form.fields["studies"].choices} == {s.id for s in epi_v2.studies}


# EPI META
@pytest.fixture
def epimeta_data(summary_data):
    """Two epidemiology meta-analysis studies (the second is unpublished)."""
    assessment = summary_data.assessment
    first = build_epimeta_data(assessment)
    second = build_epimeta_data(assessment, published=False)
    return SimpleNamespace(assessment=assessment, first=first, second=second)


@pytest.mark.django_db
class TestEpiMetaResultPrefilter:
    cls = epimeta.EpiMetaResultPrefilter

    def test_assessment(self, epimeta_data):
        build_epimeta_data()
        selected = run(self.cls, epimeta_data.assessment)
        assert selected == {epimeta_data.first.result.id, epimeta_data.second.result.id}

    def test_published_only(self, epimeta_data):
        selected = run(self.cls, epimeta_data.assessment, published_only=True)
        assert selected == {epimeta_data.first.result.id}

    def test_studies(self, epimeta_data):
        for side in (epimeta_data.first, epimeta_data.second):
            selected = run(self.cls, epimeta_data.assessment, studies=[side.study.id])
            assert selected == {side.result.id}

    def test_set_form_options(self, epimeta_data):
        fs = self.cls(data=None, assessment=epimeta_data.assessment)
        form = fs.form
        fs.set_form_options(form)
        assert {c[0] for c in form.fields["studies"].choices} == {
            epimeta_data.first.study.id,
            epimeta_data.second.study.id,
        }


# ECO
@pytest.fixture
def eco_data(summary_data):
    """Two ecology studies (the second is unpublished)."""
    assessment = summary_data.assessment
    first = build_eco_data(assessment)
    second = build_eco_data(assessment)
    second.study.published = False
    second.study.save()
    return SimpleNamespace(assessment=assessment, first=first, second=second)


@pytest.mark.django_db
class TestEcoResultPrefilter:
    cls = eco.EcoResultPrefilter

    def test_assessment(self, eco_data):
        build_eco_data(baker.make("assessment.Assessment"))
        selected = run(self.cls, eco_data.assessment)
        assert selected == {eco_data.first.result.id, eco_data.second.result.id}

    def test_published_only(self, eco_data):
        selected = run(self.cls, eco_data.assessment, published_only=True)
        assert selected == {eco_data.first.result.id}

    def test_studies(self, eco_data):
        for side in (eco_data.first, eco_data.second):
            selected = run(self.cls, eco_data.assessment, studies=[side.study.id])
            assert selected == {side.result.id}

    def test_set_form_options(self, eco_data):
        fs = self.cls(data=None, assessment=eco_data.assessment)
        form = fs.form
        fs.set_form_options(form)
        assert {c[0] for c in form.fields["studies"].choices} == {
            eco_data.first.study.id,
            eco_data.second.study.id,
        }


# IN VITRO
@pytest.fixture
def invitro_data(summary_data):
    """Two in vitro studies in the assessment (the second is unpublished)."""
    assessment = summary_data.assessment
    first = build_invitro_data(assessment)
    second = build_invitro_data(assessment, published=False)
    second.chemical.name = "Chemical B"
    second.chemical.save()
    second.endpoint.effect = "Effect B"
    second.endpoint.save()
    second.category = second.endpoint.category.__class__.create_tag(
        assessment.id, name="Category B"
    )
    second.endpoint.category = second.category
    second.endpoint.save()
    return SimpleNamespace(assessment=assessment, first=first, second=second)


INVITRO_FILTERS = [
    ("studies", lambda side: [side.study.id]),
    ("effects", lambda side: [side.endpoint.effect]),
    ("categories", lambda side: [side.endpoint.category_id]),
    ("chemicals", lambda side: [side.chemical.name]),
    ("effect_tags", lambda side: [side.effect_tag.id]),
]


@pytest.mark.django_db
class TestInvitroOutcomePrefilter:
    cls = invitro.InvitroOutcomePrefilter

    def test_assessment(self, invitro_data):
        build_invitro_data()
        selected = run(self.cls, invitro_data.assessment)
        assert selected == {invitro_data.first.endpoint.id, invitro_data.second.endpoint.id}

    def test_published_only(self, invitro_data):
        selected = run(self.cls, invitro_data.assessment, published_only=True)
        assert selected == {invitro_data.first.endpoint.id}

    @pytest.mark.parametrize(("field", "getter"), INVITRO_FILTERS)
    def test_filters(self, invitro_data, field, getter):
        for side in (invitro_data.first, invitro_data.second):
            selected = run(self.cls, invitro_data.assessment, **{field: getter(side)})
            assert selected == {side.endpoint.id}
        assert run(self.cls, invitro_data.assessment, **{field: missing(getter(side))}) == set()

    def test_set_form_options(self, invitro_data):
        fs = self.cls(data=None, assessment=invitro_data.assessment)
        form = fs.form
        fs.set_form_options(form)
        fields = form.fields
        # all studies are included, including the bioassay study in the assessment
        assert {c[0] for c in fields["studies"].choices} >= {
            invitro_data.first.study.id,
            invitro_data.second.study.id,
        }
        assert {c[0] for c in fields["effects"].choices} == {"viability", "Effect B"}
        assert {c[1] for c in fields["chemicals"].choices} == {"Bisphenol A", "Chemical B"}
        assert {"Category 1", "Category B"} <= {c[1] for c in fields["categories"].choices}
        assert len(fields["effect_tags"].choices) == 2


@pytest.mark.django_db
class TestInvitroStudyPrefilter:
    cls = invitro.InvitroStudyPrefilter

    def test_assessment(self, invitro_data):
        baker.make("study.Study", assessment=invitro_data.assessment, bioassay=True)
        selected = run(self.cls, invitro_data.assessment)
        assert selected == {invitro_data.first.study.id, invitro_data.second.study.id}

    def test_published_only(self, invitro_data):
        selected = run(self.cls, invitro_data.assessment, published_only=True)
        assert selected == {invitro_data.first.study.id}

    @pytest.mark.parametrize(("field", "getter"), INVITRO_FILTERS)
    def test_filters(self, invitro_data, field, getter):
        for side in (invitro_data.first, invitro_data.second):
            selected = run(self.cls, invitro_data.assessment, **{field: getter(side)})
            assert selected == {side.study.id}
        assert run(self.cls, invitro_data.assessment, **{field: missing(getter(side))}) == set()

    def test_set_form_options(self, invitro_data):
        fs = self.cls(data=None, assessment=invitro_data.assessment)
        form = fs.form
        fs.set_form_options(form)
        fields = form.fields
        assert {c[0] for c in fields["studies"].choices} == {
            invitro_data.first.study.id,
            invitro_data.second.study.id,
        }
        assert {c[0] for c in fields["effects"].choices} == {"viability", "Effect B"}
        assert {c[1] for c in fields["chemicals"].choices} == {"Bisphenol A", "Chemical B"}
