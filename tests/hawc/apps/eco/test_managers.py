import pytest
from model_bakery import baker

from hawc.apps.eco import models


@pytest.fixture
def unpublished(eco_data):
    """Eco objects for a second, unpublished study in the same assessment."""
    study = baker.make("study.Study", assessment=eco_data.assessment, eco=True, published=False)
    design = baker.make(
        "eco.Design",
        study=study,
        design=eco_data.vocab.design_type,
        study_setting=eco_data.vocab.setting,
    )
    cause = baker.make("eco.Cause", study=study, term=eco_data.terms.child)
    effect = baker.make("eco.Effect", study=study, term=eco_data.terms.other)
    result = baker.make(
        "eco.Result",
        design=design,
        cause=cause,
        effect=effect,
        relationship_direction=0,
        statistical_sig_type=eco_data.vocab.sig_type,
    )
    return result


@pytest.mark.django_db
class TestPublishedOnly:
    @pytest.mark.parametrize("manager", ["Design", "Cause", "Effect", "Result"])
    def test_published_only(self, eco_data, unpublished, manager):
        qs = getattr(models, manager).objects.all()
        assert qs.count() == 2
        assert qs.published_only(False).count() == 2
        published = qs.published_only(True)
        assert published.count() == 1
        assert published.get().get_study() == eco_data.study


@pytest.mark.django_db
class TestDesignManager:
    def test_study_df(self, eco_data, unpublished):
        qs = eco_data.study.__class__.objects.filter(id=eco_data.study.id)
        df = models.Design.objects.study_df(qs)
        assert len(df) == 1
        row = df.iloc[0].to_dict()
        assert row["study_id"] == eco_data.study.id
        assert row["short_citation"] == "Foo et al. 2020"
        assert row["designs"] == "Design 1"
        assert row["design_types"] == "Observational"
        assert row["study_settings"] == "Field"
        assert row["countries"] == "United States"
        assert row["states"] == "North Carolina"
        assert row["ecoregions"] == "Ecoregion A"
        assert row["habitats"] == "Forest"
        assert row["climates"] == "Temperate"
        assert row["causes"] == "Cause 1"
        assert row["effects"] == "Effect 1"
        assert "study-coi_reported" not in df.columns


@pytest.mark.django_db
class TestResultManager:
    def test_assessment_qs(self, eco_data, unpublished):
        assert models.Result.objects.assessment_qs(eco_data.assessment.id).count() == 2

    def test_complete(self, eco_data):
        result = models.Result.objects.all().complete().get()
        assert result == eco_data.result

    def test_complete_df(self, eco_data):
        df = models.Result.objects.all().complete().complete_df()
        assert len(df) == 1
        row = df.iloc[0].to_dict()
        assert row["study-short_citation"] == "Foo et al. 2020"
        assert row["design-name"] == "Design 1"
        assert row["design-design_type"] == "Observational"
        assert row["design-countries"] == "United States"
        assert row["cause-name"] == "Cause 1"
        assert row["cause-term"] == "Child"
        assert row["effect-term"] == "Other"
        assert row["result-name"] == "Result 1"
        assert row["result-relationship_direction"] == "Increase"
        assert row["result-statistical_sig_type"] == "p-value"
        assert row["result-measure_type"] == "Mean"
        assert row["result-variability"] == "SD"
