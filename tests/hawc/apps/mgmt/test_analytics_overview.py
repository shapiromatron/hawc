from types import SimpleNamespace

import pytest
from model_bakery import baker
from plotly.graph_objs._figure import Figure

from hawc.apps.animal import constants as animal_constants
from hawc.apps.animal.models import Endpoint, Experiment
from hawc.apps.assessment.models import DSSTox
from hawc.apps.epi.models import Country
from hawc.apps.lit import constants as lit_constants
from hawc.apps.lit.models import ReferenceFilterTag
from hawc.apps.mgmt.analytics import overview
from hawc.apps.riskofbias.models import RiskOfBiasScore
from hawc.apps.summary import constants as summary_constants

from ..bmd.data import build_bmd_data
from ..epi.data import build_epi_data
from ..epiv2.data import build_epiv2_data

NOT_REPORTED = 12
PROBABLY_LOW = 16


@pytest.fixture
def populated(mgmt_data):
    """An assessment with literature, animal, epidemiology and evaluation content."""
    assessment = mgmt_data.assessment

    # literature
    searches = {
        "search": baker.make(
            "lit.Search",
            assessment=assessment,
            search_type=lit_constants.SearchType.SEARCH,
            source=lit_constants.ReferenceDatabase.PUBMED,
        ),
        "pubmed": baker.make(
            "lit.Search",
            assessment=assessment,
            search_type=lit_constants.SearchType.IMPORT,
            source=lit_constants.ReferenceDatabase.PUBMED,
        ),
        "hero": baker.make(
            "lit.Search",
            assessment=assessment,
            search_type=lit_constants.SearchType.IMPORT,
            source=lit_constants.ReferenceDatabase.HERO,
        ),
        "ris": baker.make(
            "lit.Search",
            assessment=assessment,
            search_type=lit_constants.SearchType.IMPORT,
            source=lit_constants.ReferenceDatabase.RIS,
        ),
        "manual": baker.make(
            "lit.Search",
            assessment=assessment,
            search_type=lit_constants.SearchType.IMPORT,
            source=lit_constants.ReferenceDatabase.MANUAL,
        ),
    }
    references = [
        baker.make("lit.Reference", assessment=assessment, year=year)
        for year in (2000, 2000, 2010, None)
    ]
    searches["pubmed"].references.add(*references[:3])
    searches["hero"].references.add(references[3])
    tag_1 = ReferenceFilterTag.create_tag(assessment.id, name="Tag 1")
    tag_2 = ReferenceFilterTag.create_tag(assessment.id, name="Tag 2")
    references[0].tags.add(tag_1, tag_2)
    references[1].tags.add(tag_1)

    # animal
    animal = build_bmd_data(assessment)
    Endpoint.objects.filter(assessment=assessment).update(data_extracted=False)
    animal.continuous.name_term = baker.make("vocab.Term")
    animal.continuous.data_extracted = True
    animal.continuous.save()
    animal.dichotomous.data_extracted = True
    animal.dichotomous.save()

    # epidemiology; countries and chemicals in the builders are unique, so make room for the second
    epi = build_epi_data(assessment)
    Country.objects.filter(name="United States").update(name="United States (v1)")
    epi.exposure.dtxsid = None
    epi.exposure.save()
    DSSTox.objects.filter(dtxsid=epi.dsstox.dtxsid).delete()
    epiv2 = build_epiv2_data(assessment)

    # study evaluation
    metric = baker.make("riskofbias.RiskOfBiasMetric", domain__assessment=assessment, responses=1)
    final = baker.make("riskofbias.RiskOfBias", study=animal.study, final=True, active=True)
    baker.make("riskofbias.RiskOfBias", study=animal.study, final=False, active=True)
    RiskOfBiasScore.objects.filter(riskofbias__study=animal.study).delete()
    RiskOfBiasScore.objects.bulk_create(
        [
            RiskOfBiasScore(riskofbias=final, metric=metric, score=score)
            for score in (NOT_REPORTED, PROBABLY_LOW, PROBABLY_LOW, 99)
        ]
    )

    # summaries
    for visual_type in (
        summary_constants.VisualType.PRISMA,
        summary_constants.VisualType.PRISMA,
        summary_constants.VisualType.PLOTLY,
    ):
        baker.make("summary.Visual", assessment=assessment, visual_type=visual_type)
    for table_type in (summary_constants.TableType.GENERIC, summary_constants.TableType.GENERIC):
        baker.make("summary.SummaryTable", assessment=assessment, table_type=table_type)

    return SimpleNamespace(
        data=mgmt_data,
        assessment=assessment,
        animal=animal,
        epi=epi,
        epiv2=epiv2,
        references=references,
        searches=searches,
    )


@pytest.mark.django_db
class TestLiterature:
    def test_search_count(self, populated):
        data = populated.data
        # manually added searches aren't counted
        assert overview.get_search_count(data.assessment.id) == 4

    def test_search_source(self, populated):
        data = populated.data
        assert overview.get_search_source(data.assessment.id) == {
            "searches": 1,
            "imports": 3,
            "pubmed_imports": 1,
            "hero_imports": 1,
            "ris_imports": 1,
        }

    def test_search_refs_df(self, populated):
        data = populated.data
        df = overview.search_refs_df(data.assessment.id)
        assert list(df.columns) == ["created", "title", "num_refs"]
        assert sorted(df["num_refs"]) == [0, 0, 0, 0, 1, 3] or sorted(df["num_refs"])[-2:] == [1, 3]

    def test_refs_per_import_plot(self, populated):
        data = populated.data
        fig = overview.refs_per_import_plot(data.assessment.id)
        assert isinstance(fig, Figure)
        assert fig.layout.xaxis.type == "log"
        assert sorted(fig.data[0].x) == [1, 3]

    def test_refs_per_import_plot_empty(self, mgmt_data):
        fig = overview.refs_per_import_plot(mgmt_data.assessment.id)
        assert fig.layout.annotations[0].text == "No Data Available"

    def test_total_n_refs(self, populated):
        data, references = populated.data, populated.references
        total = overview.total_n_refs(data.assessment.id)
        assert total >= len(references)
        assert total == data.assessment.references.count()

    def test_refs_by_year(self, populated):
        data = populated.data
        df = overview.refs_by_year_df(data.assessment.id)
        assert list(df.columns) == ["year", "nyear"]
        rows = {row["year"]: row["nyear"] for row in df.to_dict("records")}
        assert rows[2000] == 2
        assert rows[2010] == 1

    def test_refs_by_year_plot(self, populated):
        data = populated.data
        fig = overview.refs_by_year_plot(data.assessment.id)
        assert isinstance(fig, Figure)
        assert fig.layout.title.text.startswith("<sub>Total:")
        assert fig.layout.yaxis.type == "log"

    def test_refs_by_year_plot_empty(self, mgmt_data):
        from hawc.apps.lit.models import Reference

        Reference.objects.filter(assessment=mgmt_data.assessment).update(year=None)
        fig = overview.refs_by_year_plot(mgmt_data.assessment.id)
        assert fig.layout.annotations[0].text == "No Data Available"

    def test_tags(self, populated):
        data = populated.data
        df = overview.ntags_nrefs_df(data.assessment.id)
        counts = dict(zip(df["ntags"], df["num_refs"], strict=True))
        assert counts[2] == 1
        assert counts[1] == 1
        assert overview.n_tags_per_ref(data.assessment.id)["ntags"].max() == 2

    def test_tags_breakdown(self, populated):
        data = populated.data
        breakdown = overview.ref_tags_breakdown(data.assessment.id)
        assert breakdown["with_tags"] == 2
        assert breakdown["no_tags"] == data.assessment.references.count() - 2
        assert breakdown["total_tags_applied"] == 3

    def test_tags_plot(self, populated):
        data = populated.data
        fig = overview.refs_tags_plot(data.assessment.id)
        assert isinstance(fig, Figure)
        assert fig.layout.xaxis.type == "log"

    def test_tags_plot_empty(self, db):
        from model_bakery import baker

        assessment = baker.make("assessment.Assessment")
        fig = overview.refs_tags_plot(assessment.id)
        assert fig.layout.annotations[0].text == "No Data Available"
        breakdown = overview.ref_tags_breakdown(assessment.id)
        assert breakdown == {"no_tags": 0, "with_tags": 0, "total_tags_applied": 0}


@pytest.mark.django_db
class TestStudies:
    def test_study_classifications(self, populated):
        data = populated.data
        counts = overview.study_classifications(data.assessment.id)
        # 2 management studies, 1 animal, 1 epi, 1 epiv2
        assert counts["total"] == 5
        assert counts["animal"] == 1
        assert counts["epi"] == 1
        assert counts["epiv2"] == 1
        assert counts["rob"] == 1
        assert counts["published"] + counts["unpublished"] == 5
        assert counts["unpublished"] == 1

    def test_study_classifications_all_published(self, mgmt_data):
        from hawc.apps.study.models import Study

        Study.objects.filter(assessment=mgmt_data.assessment).update(published=True)
        counts = overview.study_classifications(mgmt_data.assessment.id)
        assert (counts["published"], counts["unpublished"]) == (2, 0)

    def test_study_classifications_none_published(self, mgmt_data):
        from hawc.apps.study.models import Study

        Study.objects.filter(assessment=mgmt_data.assessment).update(published=False)
        counts = overview.study_classifications(mgmt_data.assessment.id)
        assert (counts["published"], counts["unpublished"]) == (0, 2)


@pytest.mark.django_db
class TestAnimal:
    def test_animal_counts(self, populated):
        data = populated.data
        assert overview.animal_counts(data.assessment.id) == {
            "studies": 1,
            "experiments": 1,
            "animal_groups": 1,
            "endpoints": 5,
        }

    def test_animal_counts_empty(self, mgmt_data):
        assert overview.animal_counts(mgmt_data.assessment.id) == {
            "studies": 0,
            "experiments": 0,
            "animal_groups": 0,
            "endpoints": 0,
        }

    def test_endpoints_extracted(self, populated):
        assert overview.endpoints_extracted(populated.assessment.id) == 2

    def test_endpoints_ehv(self, populated):
        assert overview.endpoints_ehv(populated.assessment.id) == 1

    def test_dose_response_groups(self, populated):
        assert overview.n_dose_response_groups(populated.assessment.id) == 25

    def test_experiment_type_plot(self, populated):
        data = populated.data
        Experiment.objects.filter(study__assessment=data.assessment).update(
            type=animal_constants.ExperimentType.CH
        )
        fig = overview.experiment_type_plot(data.assessment.id)
        assert isinstance(fig, Figure)
        assert list(fig.data[0].y) == ["Chronic (>90 days)"]
        assert list(fig.data[0].x) == [1]

    def test_experiment_type_plot_empty(self, mgmt_data):
        fig = overview.experiment_type_plot(mgmt_data.assessment.id)
        assert fig.layout.annotations[0].text == "No Data Available"


@pytest.mark.django_db
class TestSummaries:
    def test_summary_counts(self, populated):
        data = populated.data
        counts = overview.summary_counts(data.assessment.id)
        assert counts["visual"] == 3
        assert counts["table"] == 2
        assert isinstance(counts["visual_barchart"], Figure)
        assert isinstance(counts["table_barchart"], Figure)
        assert set(counts["visual_barchart"].data[0].y) == {"Prisma", "Plotly"}
        assert set(counts["table_barchart"].data[0].y) == {"Generic"}

    def test_summary_counts_empty(self, mgmt_data):
        counts = overview.summary_counts(mgmt_data.assessment.id)
        assert (counts["visual"], counts["table"]) == (0, 0)
        for key in ("visual_barchart", "table_barchart"):
            assert counts[key].layout.annotations[0].text == "No Data Available"


@pytest.mark.django_db
class TestEpidemiology:
    def test_epi_counts(self, populated):
        assert overview.epi_counts(populated.assessment.id) == {
            "n_epi_studies": 1,
            "n_epi_outcomes": 1,
        }

    def test_study_pop_design_plot(self, populated):
        fig = overview.study_pop_design_plot(populated.assessment.id)
        assert list(fig.data[0].y) == ["Cohort"]

    def test_study_pop_design_plot_empty(self, mgmt_data):
        fig = overview.study_pop_design_plot(mgmt_data.assessment.id)
        assert fig.layout.annotations[0].text == "No Data Available"

    def test_epiv2_counts(self, populated):
        assert overview.epiv2_counts(populated.assessment.id) == {
            "n_epiv2_studies": 1,
            "n_epiv2_outcomes": 1,
        }

    def test_study_design_plot(self, populated):
        fig = overview.study_design_plot(populated.assessment.id)
        assert list(fig.data[0].y) == ["Cohort"]

    def test_study_design_plot_empty(self, mgmt_data):
        fig = overview.study_design_plot(mgmt_data.assessment.id)
        assert fig.layout.annotations[0].text == "No Data Available"


@pytest.mark.django_db
class TestRiskOfBias:
    def test_rob_counts(self, populated):
        counts = overview.rob_counts(populated.assessment.id)
        assert counts == {"n_robs": 2, "n_final": 1, "n_scores": 4}

    def test_rob_score_plot(self, populated):
        fig = overview.rob_score_plot(populated.assessment.id)
        labels = set(fig.data[0].y)
        assert labels == {"Not reported", "Probably low risk of bias", "Unknown"}
        counts = dict(zip(fig.data[0].y, fig.data[0].x, strict=True))
        assert counts["Probably low risk of bias"] == 2

    def test_rob_score_plot_empty(self, mgmt_data):
        fig = overview.rob_score_plot(mgmt_data.assessment.id)
        assert fig.layout.annotations[0].text == "No Data Available"
        assert overview.rob_counts(mgmt_data.assessment.id) == {
            "n_robs": 0,
            "n_final": 0,
            "n_scores": 0,
        }


@pytest.mark.django_db
class TestBarchartCountPlot:
    def test_plot(self):
        import pandas as pd

        df = pd.DataFrame({"type": ["a", "b"], "count": [1, 2]})
        fig = overview.barchart_count_plot(df, labels={"type": "Kind"})
        assert fig.data[0].orientation == "h"
        assert list(fig.data[0].y) == ["a", "b"]
        assert fig.layout.yaxis.title.text == "Kind"


@pytest.mark.django_db
class TestGetContextData:
    def test_context(self, populated):
        data = populated.data
        context = overview.get_context_data(data.assessment)
        assert context["assessment"] == data.assessment
        assert context["n"] == 4
        assert context["search_source"]["imports"] == 3
        assert context["study_types"]["total"] == 5
        assert context["animal_counts"]["endpoints"] == 5
        assert context["n_endpoints_extracted"] == 2
        assert context["n_endpoints_ehv"] == 1
        assert context["n_dose_res_groups"] == 25
        assert context["epi_counts"]["n_epi_studies"] == 1
        assert context["epiv2_counts"]["n_epiv2_outcomes"] == 1
        assert context["rob_counts"]["n_scores"] == 4
        assert context["summary_count"]["visual"] == 3
        for key in (
            "refs_per_import_plot",
            "refs_by_year_plot",
            "refs_tags_plot",
            "experiment_type_plot",
            "study_pop_design_plot",
            "epiv2_study_design_plot",
            "rob_score_plot",
        ):
            assert isinstance(context[key], Figure), key

    def test_empty_assessment(self, mgmt_data):
        context = overview.get_context_data(mgmt_data.assessment)
        assert context["n"] == 0
        assert context["animal_counts"]["endpoints"] == 0
        assert context["rob_counts"]["n_robs"] == 0
        assert context["refs_by_year_plot"].layout.annotations[0].text == "No Data Available"
