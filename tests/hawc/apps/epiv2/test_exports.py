import io

import pandas as pd
import pytest
from model_bakery import baker

from hawc.apps.epiv2 import exports, models


def _qs():
    return models.DataExtraction.objects.all().complete()


@pytest.fixture
def rob(epiv2_data):
    """A final risk of bias score for the study required for epi, and one which is not."""
    final = baker.make("riskofbias.RiskOfBias", study=epiv2_data.study, final=True, active=True)
    domain = baker.make("riskofbias.RiskOfBiasDomain", assessment=epiv2_data.assessment)
    metric_args = dict(
        domain=domain,
        responses=1,
        required_animal=False,
        required_epi=False,
        required_invitro=False,
    )
    metric = baker.make(
        "riskofbias.RiskOfBiasMetric", name="Confounding", **{**metric_args, "required_epi": True}
    )
    other_metric = baker.make(
        "riskofbias.RiskOfBiasMetric",
        name="Animal only",
        **{**metric_args, "required_animal": True},
    )
    # saving metrics creates a score for each review, if required for the study type
    final.scores.filter(metric=metric).update(score=16, is_default=True)
    final.scores.update_or_create(metric=other_metric, defaults=dict(score=16, is_default=True))
    return metric


@pytest.mark.django_db
class TestEpiV2Exporter:
    def test_columns(self, epiv2_data):
        df = exports.EpiV2Exporter.flat_export(_qs(), filename="test").df
        assert len(df) == 1
        prefixes = {c.split("-")[0] for c in df.columns}
        assert prefixes == {
            "study",
            "design",
            "chemical",
            "exposure",
            "exposure_level",
            "outcome",
            "adjustment_factor",
            "data_extraction",
        }
        # foreign keys are redundant with the nested modules
        for column in (
            "design-design_id",
            "chemical-design_id",
            "exposure_level-chemical_id",
            "data_extraction-outcome_id",
            "data_extraction-factors_id",
        ):
            assert column not in df.columns

    def test_values(self, epiv2_data):
        d = epiv2_data
        row = exports.EpiV2Exporter.flat_export(_qs(), filename="test").df.iloc[0]
        assert row["study-id"] == d.study.id
        assert row["study-short_citation"] == "Foo et al. 2020"
        assert row["design-pk"] == d.design.pk
        assert row["design-url"] == f"/epidemiology/design/{d.design.pk}/"
        assert row["design-study_design"] == "Cohort"
        assert row["design-source"] == "General population"
        assert row["design-age_profile"] == "Adults, Children and adolescents <18 yrs"
        assert row["design-sex"] == "Male and Female"
        assert row["design-countries"] == "United States"
        assert row["chemical-name"] == "BPA"
        assert row["chemical-DTSXID"] == "DTXSID7020182"
        assert row["exposure-measurement_type"] == "Biomonitoring, custom type"
        assert row["exposure-biomonitoring_matrix"] == "Urine"
        assert row["exposure-biomonitoring_source"] == "From participant"
        assert row["exposure-exposure_route"] == "Oral"
        assert row["exposure_level-name"] == "Level 1"
        assert row["exposure_level-variance_type"] == "SD"
        assert row["exposure_level-ci_type"] == "5th/95th percentile"
        assert row["outcome-system"] == "Cardiovascular"
        assert row["outcome-endpoint"] == "Systolic"
        assert row["adjustment_factor-name"] == "Set A"
        assert row["data_extraction-effect_estimate"] == 1.2
        assert row["data_extraction-ci_type"] == "5th/95th percentile"
        assert row["data_extraction-variance_type"] == "N/A"
        assert row["data_extraction-significant"] == "Yes"
        assert row["data_extraction-adverse_direction"] == "up"
        assert row["data_extraction-adverse_direction_display"] == "↑"

    def test_no_adjustment_factor(self, epiv2_data):
        epiv2_data.data_extraction.factors = None
        epiv2_data.data_extraction.save()
        df = exports.EpiV2Exporter.flat_export(_qs(), filename="test").df
        assert len(df) == 1
        assert df.iloc[0]["adjustment_factor-name"] in ("", None) or pd.isna(
            df.iloc[0]["adjustment_factor-name"]
        )


@pytest.mark.django_db
class TestEpiV2ExporterWithRob:
    def test_no_rob(self, epiv2_data):
        df = exports.EpiV2ExporterWithRob().get_df(_qs())
        assert not any(c.startswith("RoB") for c in df.columns)
        assert len(df) == 1

    def test_rob(self, epiv2_data, rob):
        df = exports.EpiV2ExporterWithRob().get_df(_qs())
        assert len(df) == 1
        assert "RoB (Confounding)" in df.columns
        assert "RoB (Animal only)" not in df.columns
        assert "Probably low risk of bias" in df.iloc[0]["RoB (Confounding)"]

    def test_rob_other_study_is_missing(self, epiv2_data, rob):
        # data from a study without evaluations still has the column, but no value
        study = baker.make("study.Study", assessment=epiv2_data.assessment, epi=True)
        design = baker.make("epiv2.Design", study=study, age_profile=[])
        outcome = baker.make("epiv2.Outcome", design=design)
        level = baker.make(
            "epiv2.ExposureLevel",
            design=design,
            chemical__design=design,
            exposure_measurement__design=design,
        )
        baker.make("epiv2.DataExtraction", design=design, outcome=outcome, exposure_level=level)
        df = exports.EpiV2ExporterWithRob().get_df(_qs())
        assert len(df) == 2
        assert df["RoB (Confounding)"].isna().sum() == 1


@pytest.mark.django_db
class TestEpiFlatComplete:
    def test_build_export(self, epiv2_data, rob):
        export = exports.EpiFlatComplete(_qs(), filename="epi-test").build_export()
        assert export.filename == "epi-test"
        assert len(export.df) == 1
        assert export.df.iloc[0]["outcome-endpoint"] == "Systolic"
        assert "RoB (Confounding)" in export.df.columns


@pytest.mark.django_db
class TestTabularExport:
    def _sheets(self, f) -> dict[str, pd.DataFrame]:
        return pd.read_excel(
            io.BytesIO(f.getvalue() if hasattr(f, "getvalue") else f.read()), sheet_name=None
        )

    def test_published(self, epiv2_data):
        sheets = self._sheets(exports.tabular_export(epiv2_data.assessment.id, True))
        assert list(sheets) == [
            "design",
            "exposure",
            "exposure_level",
            "chemical",
            "outcome",
            "adjustment_factor",
            "data_extraction",
        ]
        assert sheets["design"]["design-summary"].tolist() == ["Population 1"]
        assert sheets["exposure"]["exposure-name"].tolist() == ["Exposure 1"]
        assert sheets["exposure_level"]["exposure_level-name"].tolist() == ["Level 1"]
        assert sheets["chemical"]["chemical-name"].tolist() == ["BPA"]
        assert sheets["outcome"]["outcome-endpoint"].tolist() == ["Systolic"]
        assert sheets["adjustment_factor"]["adjustment_factor-name"].tolist() == ["Set A"]
        assert len(sheets["data_extraction"]) == 1
        # communications are only included for unpublished data
        assert not any("communications" in c for c in sheets["design"].columns)

    def test_published_only_excludes_unpublished(self, epiv2_data):
        epiv2_data.study.published = False
        epiv2_data.study.save()
        sheets = self._sheets(exports.tabular_export(epiv2_data.assessment.id, True))
        assert all(len(df) == 0 for df in sheets.values())

        sheets = self._sheets(exports.tabular_export(epiv2_data.assessment.id, False))
        assert all(len(df) == 1 for df in sheets.values())

    def test_unpublished_includes_communications(self, epiv2_data):
        epiv2_data.study.set_communications("A message")
        sheets = self._sheets(exports.tabular_export(epiv2_data.assessment.id, False))
        assert sheets["design"]["study-internal_communications-message"].tolist() == ["A message"]

    def test_other_assessment_excluded(self, epiv2_data):
        other = baker.make("assessment.Assessment")
        sheets = self._sheets(exports.tabular_export(other.id, False))
        assert all(len(df) == 0 for df in sheets.values())
