import pandas as pd
import pytest
from model_bakery import baker

from hawc.apps.epiv2 import managers, models
from hawc.apps.study.models import Study


@pytest.mark.django_db
class TestDesignManager:
    def test_queryset_type(self):
        assert isinstance(models.Design.objects.all(), managers.DesignQuerySet)

    def test_complete(self, epiv2_data, django_assert_num_queries):
        # one query for designs; one for each prefetched relation
        with django_assert_num_queries(8):
            (design,) = models.Design.objects.all().complete()
            assert design.study.short_citation == "Foo et al. 2020"
            assert [c.name for c in design.countries.all()] == ["United States"]
            assert [c.dsstox.dtxsid for c in design.chemicals.all()] == ["DTXSID7020182"]
            assert [e.name for e in design.exposures.all()] == ["Exposure 1"]
            assert [o.endpoint for o in design.outcomes.all()] == ["Systolic"]
            assert [a.name for a in design.adjustment_factors.all()] == ["Set A"]
            (level,) = design.exposure_levels.all()
            assert level.chemical.name == "BPA"
            assert level.exposure_measurement.name == "Exposure 1"
            (extraction,) = design.data_extractions.all()
            assert extraction.factors.name == "Set A"
            assert extraction.outcome.endpoint == "Systolic"
            assert extraction.exposure_level.name == "Level 1"

    def test_get_qs(self, epiv2_data):
        other = baker.make("epiv2.Design", study__assessment=baker.make("assessment.Assessment"))
        assert list(models.Design.objects.get_qs(epiv2_data.assessment.id)) == [epiv2_data.design]
        assert list(models.Design.objects.get_qs()) == [epiv2_data.design, other]

    def test_study_df(self, epiv2_data):
        qs = Study.objects.assessment_qs(epiv2_data.assessment.id).filter(epi=True)
        df = models.Design.objects.study_df(qs)
        assert isinstance(df, pd.DataFrame)
        (row,) = df.to_dict("records")
        assert row["study_id"] == epiv2_data.study.id
        assert row["short_citation"] == "Foo et al. 2020"
        assert row["design_summary"] == "Population 1"
        assert row["study_design"] == "Cohort"
        assert row["countries"] == "United States"
        assert row["design_source"] == "General population"
        assert row["age_profile"] == "Adults|Children and adolescents <18 yrs"
        assert row["participant_n"] == "100"
        assert row["chemical_name"] == "BPA"
        assert row["exposure_name"] == "Exposure 1"
        assert row["exposure_measurement_type"] == "Biomonitoring|custom type"
        assert row["exposure_biomonitoring_matrix"] == "Urine"
        assert row["exposure_route"] == "Oral"
        assert row["outcome_system"] == "Cardiovascular"
        assert row["outcome_effect"] == "Blood pressure"
        assert row["outcome_endpoint"] == "Systolic"
        # removed columns
        for column in ("coi_reported", "funding_source", "published", "summary"):
            assert column not in df.columns

    def test_study_df_excludes_unextracted(self, epiv2_data):
        # study without a design is not included
        baker.make("study.Study", assessment=epiv2_data.assessment, epi=True)
        qs = Study.objects.assessment_qs(epiv2_data.assessment.id).filter(epi=True)
        df = models.Design.objects.study_df(qs)
        assert df["study_id"].tolist() == [epiv2_data.study.id]

    def test_study_df_empty(self, db):
        df = models.Design.objects.study_df(Study.objects.none())
        assert df.empty


@pytest.mark.django_db
class TestChildManagers:
    @pytest.mark.parametrize(
        ("attr", "model"),
        [
            ("chemical", models.Chemical),
            ("exposure", models.Exposure),
            ("exposure_level", models.ExposureLevel),
            ("outcome", models.Outcome),
            ("factors", models.AdjustmentFactor),
            ("data_extraction", models.DataExtraction),
        ],
    )
    def test_assessment_qs(self, epiv2_data, attr, model):
        assert list(model.objects.assessment_qs(epiv2_data.assessment.id)) == [
            getattr(epiv2_data, attr)
        ]
        other = baker.make("assessment.Assessment")
        assert list(model.objects.assessment_qs(other.id)) == []


@pytest.mark.django_db
class TestDataExtractionQuerySet:
    def test_queryset_type(self):
        assert isinstance(models.DataExtraction.objects.all(), managers.DataExtractionQuerySet)

    def test_published_only(self, epiv2_data):
        study = baker.make("study.Study", assessment=epiv2_data.assessment, epi=True)
        design = baker.make("epiv2.Design", study=study, age_profile=[])
        outcome = baker.make("epiv2.Outcome", design=design)
        level = baker.make(
            "epiv2.ExposureLevel",
            design=design,
            chemical__design=design,
            exposure_measurement__design=design,
        )
        unpublished = baker.make(
            "epiv2.DataExtraction", design=design, outcome=outcome, exposure_level=level
        )
        qs = models.DataExtraction.objects.all()
        assert set(qs.published_only(False)) == {epiv2_data.data_extraction, unpublished}
        assert list(qs.published_only(True)) == [epiv2_data.data_extraction]

    def test_complete(self, epiv2_data, django_assert_num_queries):
        with django_assert_num_queries(2):
            (extraction,) = models.DataExtraction.objects.all().complete()
            assert extraction.design.study.short_citation == "Foo et al. 2020"
            assert extraction.exposure_level.chemical.dsstox.dtxsid == "DTXSID7020182"
            assert extraction.exposure_level.exposure_measurement.name == "Exposure 1"
            assert extraction.outcome.endpoint == "Systolic"
            assert extraction.factors.name == "Set A"
            assert [c.code for c in extraction.design.countries.all()] == ["US"]
