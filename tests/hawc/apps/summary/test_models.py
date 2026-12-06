import pandas as pd
import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker

from hawc.apps.assessment.constants import EpiVersion, RobName
from hawc.apps.common.helper import ReportExport
from hawc.apps.summary import constants, models
from hawc.apps.summary.constants import StudyType, VisualType
from hawc.apps.summary.prefilters.animal import BioassayEndpointPrefilter

from ..epi.data import build_epi_data
from ..epimeta.data import build_epimeta_data
from ..epiv2.data import build_epiv2_data
from ..invitro.data import build_invitro_data
from .data import build_eco_data


@pytest.mark.django_db
class TestSummaryTable:
    def test_str_and_urls(self, summary_data):
        table = summary_data.table
        assert str(table) == "Table 1"
        assert table.get_assessment() == summary_data.assessment
        aid = summary_data.assessment.id
        assert models.SummaryTable.get_list_url(aid) == f"/summary/assessment/{aid}/tables/"
        assert models.SummaryTable.get_api_list_url(aid).endswith(
            f"/summary-table/?assessment_id={aid}"
        )
        base = f"/summary/assessment/{aid}/tables/table-1/"
        assert table.get_absolute_url() == base
        assert table.get_update_url() == base + "update/"
        assert table.get_delete_url() == base + "delete/"
        assert table.get_api_url().endswith(f"/summary-table/{table.id}/")
        assert table.get_api_word_url().endswith(f"/summary-table/{table.id}/docx/")

    @pytest.mark.parametrize("table_type", list(constants.TableType))
    def test_build_default(self, summary_data, table_type):
        instance = models.SummaryTable.build_default(summary_data.assessment.id, table_type)
        assert instance.id is None
        assert instance.table_type == table_type
        assert instance.get_table() is not None

    def test_get_content_schema_class(self, summary_data):
        table = summary_data.table
        assert table.get_content_schema_class() is models.GenericTable
        table.table_type = 99
        with pytest.raises(ValueError, match="Table type not found: 99"):
            table.get_content_schema_class()

    def test_get_table_assessment_id(self, summary_data):
        # the assessment id comes from the object, not from saved content
        table = models.SummaryTable.build_default(
            summary_data.assessment.id, constants.TableType.STUDY_EVALUATION
        )
        table.content["assessment_id"] = -1
        assert table.get_table().assessment_id == summary_data.assessment.id

    def test_get_data(self, summary_data):
        aid = summary_data.assessment.id
        for table_type in constants.TableType:
            assert models.SummaryTable.get_data(table_type, aid) == {}

    @pytest.mark.parametrize("table_type", list(constants.TableType))
    def test_to_docx(self, summary_data, table_type):
        table = models.SummaryTable.build_default(summary_data.assessment.id, table_type)
        table.title = "Title"
        table.slug = "title"
        table.caption = "<p>A caption</p>"
        report = table.to_docx(base_url="https://example.com", landscape=False)
        assert isinstance(report, ReportExport)
        assert report.filename == "title"

    def test_to_docx_no_caption(self, summary_data):
        report = summary_data.table.to_docx()
        assert isinstance(report, ReportExport)
        assert report.filename == "table-1"

    def test_clean(self, summary_data):
        summary_data.table.clean()

    def test_clean_invalid_content(self, summary_data):
        table = summary_data.table
        table.content = {"rows": "invalid"}
        with pytest.raises(ValidationError) as exc:
            table.clean()
        assert "content" in exc.value.message_dict

    def test_clean_value_error(self, summary_data, monkeypatch):
        def fail():
            raise ValueError("bad table")

        monkeypatch.setattr(summary_data.table, "get_table", fail)
        with pytest.raises(ValidationError) as exc:
            summary_data.table.clean()
        assert exc.value.message_dict == {"content": ["bad table"]}

    def test_clean_html(self, summary_data):
        table = summary_data.table
        table.content["cells"][0]["quill_text"] = "<script>alert(1)</script>"
        with pytest.raises(ValidationError):
            table.clean()


@pytest.mark.django_db
class TestVisualBasics:
    @pytest.mark.parametrize("visual_type", list(VisualType))
    def test_all_types_can_be_built(self, summary_data, make_visual, visual_type):
        assert make_visual(visual_type).id

    def test_str_and_urls(self, summary_data, make_visual):
        visual = make_visual(VisualType.PRISMA)
        aid = summary_data.assessment.id
        assert str(visual) == "prisma"
        assert visual.get_assessment() == summary_data.assessment
        assert models.Visual.get_list_url(aid) == f"/summary/assessment/{aid}/visuals/"
        base = f"/summary/visual/assessment/{aid}/prisma/"
        assert visual.get_absolute_url() == base
        assert visual.get_update_url() == base + "update/"
        assert visual.get_delete_url() == base + "delete/"
        assert visual.get_dp_update_settings() == base + "update-settings/"
        assert visual.get_api_detail().endswith(f"/visual/{visual.id}/")
        assert visual.get_data_url().endswith(f"/visual/{visual.id}/data/")
        assert visual.get_api_heatmap_datasets().endswith(
            f"/assessment/{aid}/visual-heatmap-datasets/"
        )

    @pytest.mark.parametrize(
        ("visual_type", "expected"),
        [
            (VisualType.DATA_PIVOT_QUERY, True),
            (VisualType.DATA_PIVOT_FILE, True),
            (VisualType.PRISMA, False),
            (VisualType.ROB_HEATMAP, False),
        ],
    )
    def test_is_data_pivot(self, visual_type, expected):
        assert models.Visual(visual_type=visual_type).is_data_pivot is expected

    @pytest.mark.parametrize(
        ("visual_type", "evidence_type", "expected"),
        [
            (VisualType.PLOTLY, StudyType.OTHER, "plotly"),
            (VisualType.ROB_HEATMAP, StudyType.BIOASSAY, "risk of bias heatmap"),
            (VisualType.ROB_BARCHART, StudyType.BIOASSAY, "risk of bias barchart"),
            (VisualType.DATA_PIVOT_QUERY, StudyType.BIOASSAY, "Data pivot (animal bioassay)"),
            (VisualType.DATA_PIVOT_QUERY, StudyType.EPI, "Data pivot (epidemiology)"),
            (
                VisualType.DATA_PIVOT_QUERY,
                StudyType.EPI_META,
                "Data pivot (epidemiology meta-analysis/pooled-analysis)",
            ),
            (VisualType.DATA_PIVOT_QUERY, StudyType.IN_VITRO, "Data pivot (in vitro)"),
            (VisualType.DATA_PIVOT_QUERY, StudyType.ECO, "Data pivot (ecology)"),
            (VisualType.DATA_PIVOT_QUERY, StudyType.OTHER, "Data Pivot Query"),
        ],
    )
    def test_get_visual_type_display(self, summary_data, visual_type, evidence_type, expected):
        summary_data.assessment.rob_name = RobName.ROB
        visual = models.Visual(
            assessment=summary_data.assessment, visual_type=visual_type, evidence_type=evidence_type
        )
        assert visual.get_visual_type_display() == expected

    @pytest.mark.parametrize(
        ("visual_type", "expected"),
        [
            (VisualType.ROB_HEATMAP, "study evaluation heatmap"),
            (VisualType.ROB_BARCHART, "study evaluation barchart"),
            (VisualType.PLOTLY, "plotly"),
        ],
    )
    def test_get_visual_type_display_study_evaluation(self, summary_data, visual_type, expected):
        summary_data.assessment.rob_name = RobName.SE
        visual = models.Visual(assessment=summary_data.assessment, visual_type=visual_type)
        assert visual.get_visual_type_display() == expected


@pytest.mark.django_db
class TestHeatmapDatasets:
    def test_literature_only(self):
        assessment = baker.make("assessment.Assessment")
        datasets = models.Visual.get_heatmap_datasets(assessment).datasets
        assert [d.type for d in datasets] == ["Literature"]
        assert datasets[0].url == f"/lit/api/assessment/{assessment.id}/tag-heatmap/"

    def test_bioassay(self, summary_data):
        datasets = models.Visual.get_heatmap_datasets(summary_data.assessment).datasets
        bioassay = [d for d in datasets if d.type == "Bioassay"]
        assert len(bioassay) == 6
        assert len([d for d in bioassay if d.url.endswith("?unpublished=true")]) == 3
        assert {d.type for d in datasets} == {"Literature", "Bioassay"}

    def test_epi_v1(self, summary_data):
        assessment = summary_data.assessment
        assessment.epi_version = EpiVersion.V1
        build_epi_data(assessment)
        datasets = models.Visual.get_heatmap_datasets(assessment).datasets
        urls = [d.url for d in datasets if d.type == "Epi"]
        study = reverse("epi:api:assessment-study-heatmap", args=(assessment.id,))
        result = reverse("epi:api:assessment-result-heatmap", args=(assessment.id,))
        assert urls == [study, study + "?unpublished=true", result, result + "?unpublished=true"]

    def test_epi_v2(self):
        assessment = baker.make("assessment.Assessment", epi_version=EpiVersion.V2)
        build_epiv2_data(assessment)
        datasets = models.Visual.get_heatmap_datasets(assessment).datasets
        urls = [d.url for d in datasets if d.type == "Epi"]
        study = reverse("epiv2:api:assessment-study-export", args=(assessment.id,))
        data = reverse("epiv2:api:assessment-export", args=(assessment.id,))
        assert urls == [study, study + "?unpublished=true", data, data + "?unpublished=true"]

    def test_epi_unknown_version(self, summary_data, monkeypatch):
        summary_data.assessment.epi_version = 99
        monkeypatch.setattr(
            type(summary_data.assessment), "has_epi_data", property(lambda self: True)
        )
        with pytest.raises(ValueError, match="Unknown epi data type"):
            models.Visual.get_heatmap_datasets(summary_data.assessment)

    def test_additional_datasets(self, summary_data):
        dataset = baker.make("assessment.Dataset", assessment=summary_data.assessment, name="Foo")
        datasets = models.Visual.get_heatmap_datasets(summary_data.assessment).datasets
        assert datasets[-1].type == "Dataset"
        assert datasets[-1].name == "Dataset: Foo"
        assert datasets[-1].url == dataset.get_api_data_url()


@pytest.mark.django_db
class TestVisualData:
    def test_get_prisma_data(self, summary_data, make_visual):
        data = make_visual(VisualType.PRISMA).get_prisma_data()
        # studies are also references, which are created by a manual-import search
        assert data["references"] == [summary_data.study.id, summary_data.reference.id]
        assert {"id": summary_data.search.id, "title": "Search 1"} in data["searches"]
        assert len(data["searches"]) == 2
        assert {
            "search_id": summary_data.search.id,
            "reference_id": summary_data.reference.id,
        } in data["reference_search_pairs"]
        assert len(data["reference_search_pairs"]) == 1
        assert [pair["reference_id"] for pair in data["reference_tag_pairs"]] == [
            summary_data.reference.id
        ]
        assert any(tag["name"] == "Tag 1" for tag in data["tags"])
        assert data["reference_detail_url"].endswith("?action=venn_reference_list")

    def test_get_data_and_read_config(self, make_visual):
        prisma = make_visual(VisualType.PRISMA)
        assert prisma.get_data() == prisma.get_prisma_data()
        config = prisma.read_config()
        assert config["settings"] == prisma.settings
        assert config["api_data_url"].endswith(f"/visual/{prisma.id}/json_data/")

        tagtree = make_visual(VisualType.LITERATURE_TAGTREE)
        assert tagtree.get_data() == {}
        assert tagtree.read_config() == {}

    def test_get_rob_data(self, summary_data, make_visual):
        visual = make_visual(VisualType.ROB_HEATMAP)
        data = visual.get_rob_data()
        assert [m["id"] for m in data["metrics"]] == [summary_data.metric.id]
        scores = list(data["scores"])
        assert [s["id"] for s in scores] == [summary_data.score.id]
        assert scores[0]["score_label"] == "Definitely low risk of bias"

    def test_get_plotly_from_json(self, make_visual):
        figure = make_visual(VisualType.PLOTLY).get_plotly_from_json()
        assert list(figure.data[0].x) == [1, 2]

        with pytest.raises(ValueError, match="Incorrect visual type"):
            make_visual(VisualType.PRISMA).get_plotly_from_json()

        invalid = make_visual(
            VisualType.PLOTLY, title="bad", slug="bad", settings={"data": [{"type": "nope"}]}
        )
        with pytest.raises(ValueError):
            invalid.get_plotly_from_json()


@pytest.mark.django_db
class TestVisualPrefilters:
    def test_get_filterset_class(self, make_visual):
        crossview = make_visual(VisualType.BIOASSAY_CROSSVIEW)
        assert crossview.get_filterset_class().__name__ == "BioassayEndpointPrefilter"
        heatmap = make_visual(VisualType.ROB_HEATMAP)
        assert heatmap.get_filterset_class().__name__ == "BioassayStudyPrefilter"

    def test_get_filterset(self, summary_data, make_visual):
        visual = make_visual(VisualType.ROB_HEATMAP)
        fs = visual.get_filterset({}, summary_data.assessment)
        assert fs.assessment == summary_data.assessment

    def test_get_endpoints_aggregation(self, summary_data, make_visual):
        endpoints = make_visual(VisualType.BIOASSAY_AGGREGATION).get_endpoints()
        assert set(endpoints) == {
            summary_data.bioassay.continuous,
            summary_data.bioassay.dichotomous,
        }

    def test_get_endpoints_crossview(self, summary_data, make_visual):
        visual = make_visual(
            VisualType.BIOASSAY_CROSSVIEW,
            prefilters={"cb_systems": True, "systems": ["nope"]},
        )
        assert visual.get_endpoints().count() == 0

        visual.prefilters = {}
        assert set(visual.get_endpoints()) == set(
            summary_data.bioassay.animal_group.endpoints.all()
        )

        # endpoints without matching dose units are not included
        visual.dose_units = baker.make("assessment.DoseUnits", name="other")
        assert visual.get_endpoints().count() == 0

    def test_get_endpoints_other(self, make_visual):
        assert make_visual(VisualType.PRISMA).get_endpoints().count() == 0

    def test_get_studies(self, summary_data, make_visual):
        for visual_type in (VisualType.ROB_HEATMAP, VisualType.ROB_BARCHART):
            visual = make_visual(visual_type, title=str(visual_type), slug=str(visual_type))
            assert list(visual.get_studies()) == [summary_data.study]
        assert make_visual(VisualType.PRISMA).get_studies().count() == 0

        # unpublished studies can be excluded with a prefilter
        visual.prefilters = {"published_only": True}
        summary_data.study.published = False
        summary_data.study.save()
        assert visual.get_studies().count() == 0


@pytest.mark.django_db
class TestVisualDataFrames:
    @pytest.mark.parametrize("visual_type", [VisualType.BIOASSAY_CROSSVIEW, VisualType.PRISMA])
    def test_unsupported(self, make_visual, visual_type):
        with pytest.raises(ValueError, match="Not supported"):
            make_visual(visual_type).data_df()

    @pytest.mark.parametrize("visual_type", [VisualType.ROB_HEATMAP, VisualType.ROB_BARCHART])
    def test_rob(self, summary_data, make_visual, visual_type):
        visual = make_visual(visual_type)
        assert visual.data_df()["rob-score_id"].tolist() == [summary_data.score.id]

        # settings can filter by metric, or exclude scores
        visual.settings = {"included_metrics": [], "excluded_score_ids": []}
        assert visual.data_df().empty
        assert len(visual.data_df(use_settings=False)) == 1
        visual.settings = {
            "included_metrics": [summary_data.metric.id],
            "excluded_score_ids": [summary_data.score.id],
        }
        assert visual.data_df().empty

    def test_rob_inactive(self, summary_data, make_visual):
        visual = make_visual(VisualType.ROB_HEATMAP)
        summary_data.riskofbias.active = False
        summary_data.riskofbias.save()
        assert visual.data_df().empty

    def test_data_pivot_file(self, make_visual):
        df = make_visual(VisualType.DATA_PIVOT_FILE).data_df()
        assert isinstance(df, pd.DataFrame)
        assert df.to_dict(orient="records") == [{"a": 1, "b": 2}, {"a": 3, "b": 4}]

    @pytest.mark.parametrize("export_style", list(constants.ExportStyle))
    def test_data_pivot_query_bioassay(self, summary_data, make_visual, export_style):
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            prefilters={"prefilters": {}, "export_style": export_style, "preferred_units": []},
        )
        df = visual.data_df()
        assert not df.empty
        assert summary_data.bioassay.continuous.id in set(df["endpoint id"])

    def test_data_pivot_query_bioassay_preferred_units(self, summary_data, make_visual):
        units = summary_data.bioassay.other_units
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            prefilters={
                "prefilters": {},
                "export_style": constants.ExportStyle.EXPORT_ENDPOINT,
                "preferred_units": [units.id],
            },
        )
        df = visual.data_df()
        assert set(df["dose units"]) == {"ppm"}

    def test_data_pivot_query_bioassay_prefilter(self, make_visual):
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            prefilters={
                "prefilters": {"cb_systems": True, "systems": ["nope"]},
                "export_style": constants.ExportStyle.EXPORT_ENDPOINT,
                "preferred_units": [],
            },
        )
        assert visual.data_df().empty

    def test_data_pivot_query_unknown_export_style(self, make_visual):
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            prefilters={"prefilters": {}, "export_style": 99, "preferred_units": []},
        )
        with pytest.raises(ValueError, match="Unknown export type"):
            visual.data_df()

    def test_data_pivot_query_epi_v1(self, summary_data, make_visual):
        summary_data.assessment.epi_version = EpiVersion.V1
        summary_data.assessment.save()
        build_epi_data(summary_data.assessment)
        visual = make_visual(VisualType.DATA_PIVOT_QUERY, evidence_type=StudyType.EPI)
        assert not visual.data_df().empty

    def test_data_pivot_query_epi_v2(self):
        assessment = baker.make("assessment.Assessment", epi_version=EpiVersion.V2)
        build_epiv2_data(assessment)
        visual = baker.make(
            "summary.Visual",
            assessment=assessment,
            visual_type=VisualType.DATA_PIVOT_QUERY,
            evidence_type=StudyType.EPI,
            settings={},
            prefilters={"prefilters": {}, "export_style": 0, "preferred_units": []},
        )
        assert not visual.data_df().empty

    def test_data_pivot_query_epi_meta(self, summary_data, make_visual):
        build_epimeta_data(summary_data.assessment)
        visual = make_visual(VisualType.DATA_PIVOT_QUERY, evidence_type=StudyType.EPI_META)
        assert not visual.data_df().empty

    @pytest.mark.parametrize("export_style", list(constants.ExportStyle))
    def test_data_pivot_query_in_vitro(self, summary_data, make_visual, export_style):
        build_invitro_data(summary_data.assessment)
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            evidence_type=StudyType.IN_VITRO,
            prefilters={"prefilters": {}, "export_style": export_style, "preferred_units": []},
        )
        assert not visual.data_df().empty

    def test_data_pivot_query_eco(self, summary_data, make_visual):
        build_eco_data(summary_data.assessment)
        visual = make_visual(VisualType.DATA_PIVOT_QUERY, evidence_type=StudyType.ECO)
        assert not visual.data_df().empty

    def test_data_pivot_query_in_vitro_unknown_export_style(self, summary_data, make_visual):
        build_invitro_data(summary_data.assessment)
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            evidence_type=StudyType.IN_VITRO,
            prefilters={"prefilters": {}, "export_style": 99, "preferred_units": []},
        )
        with pytest.raises(ValueError, match="Unknown export type"):
            visual.data_df()

    def test_data_pivot_query_unknown_evidence_type(self, make_visual, monkeypatch):
        # evidence types without an exporter have no prefilter; fake one to reach the exporter
        monkeypatch.setattr(
            models.prefilters,
            "get_prefilter_cls",
            lambda visual_type, study_type, assessment: BioassayEndpointPrefilter,
        )
        visual = make_visual(VisualType.DATA_PIVOT_QUERY, evidence_type=StudyType.OTHER)
        with pytest.raises(ValueError, match="Unknown export type"):
            visual.data_df()

    def test_data_pivot_query_no_prefilter(self, make_visual):
        visual = make_visual(VisualType.DATA_PIVOT_QUERY, evidence_type=StudyType.OTHER)
        with pytest.raises(KeyError):
            visual.data_df()
