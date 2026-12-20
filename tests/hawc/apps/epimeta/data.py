import datetime
from types import SimpleNamespace

from model_bakery import baker

from hawc.apps.epi.models import AdjustmentFactor, Criteria, ResultMetric
from hawc.apps.epimeta import constants


def build_epimeta_data(assessment=None, published: bool = True, **study_kwargs) -> SimpleNamespace:
    """Build a small, complete epidemiology meta-analysis object graph.

    Creates a study with a protocol, inclusion/exclusion criteria, and one meta-result with an
    adjustment factor and two single results. Not a fixture, so that other apps can reuse it.
    """
    assessment = assessment or baker.make("assessment.Assessment")
    study = baker.make(
        "study.Study",
        assessment=assessment,
        epi_meta=True,
        published=published,
        short_citation=study_kwargs.pop("short_citation", "Foo et al. 2020"),
        **study_kwargs,
    )
    single_study = baker.make(
        "study.Study",
        assessment=assessment,
        epi=True,
        published=published,
        short_citation="Bar et al. 2019",
    )
    metric, _ = ResultMetric.objects.get_or_create(
        metric="relative risk",
        defaults={"abbreviation": "RR", "isLog": True, "showForestPlot": True, "order": 100},
    )
    # criteria and factors are unique per assessment, and the assessment may be reused
    inclusion, _ = Criteria.objects.get_or_create(
        assessment=assessment, description="Included in humans"
    )
    exclusion, _ = Criteria.objects.get_or_create(
        assessment=assessment, description="Review article"
    )
    factor, _ = AdjustmentFactor.objects.get_or_create(assessment=assessment, description="Age")
    protocol = baker.make(
        "epimeta.MetaProtocol",
        study=study,
        name="Protocol 1",
        protocol_type=constants.MetaProtocol.META,
        lit_search_strategy=constants.MetaLitSearch.SYSTEMATIC,
        lit_search_notes="searched pubmed",
        lit_search_start_date=datetime.date(2000, 1, 1),
        lit_search_end_date=datetime.date(2020, 1, 1),
        total_references=100,
        total_studies_identified=10,
        notes="protocol notes",
    )
    protocol.inclusion_criteria.add(inclusion)
    protocol.exclusion_criteria.add(exclusion)
    result = baker.make(
        "epimeta.MetaResult",
        protocol=protocol,
        label="Result 1",
        data_location="Figure 1",
        health_outcome="asthma",
        health_outcome_notes="outcome notes",
        exposure_name="folic acid",
        exposure_details="exposure details",
        number_studies=3,
        metric=metric,
        statistical_notes="statistical notes",
        n=1000,
        estimate=1.5,
        heterogeneity="I2=0%",
        lower_ci=1.1,
        upper_ci=2.0,
        ci_units=0.95,
        notes="result notes",
    )
    result.adjustment_factors.add(factor)
    singles = [
        baker.make(
            "epimeta.SingleResult",
            meta_result=result,
            study=single_study,
            exposure_name="Single 1",
            weight=0.6,
            n=600,
            estimate=1.4,
            lower_ci=1.0,
            upper_ci=1.9,
            ci_units=0.95,
            notes="single notes",
        ),
        baker.make(
            "epimeta.SingleResult",
            meta_result=result,
            study=None,
            exposure_name="Single 2",
            weight=0.4,
            n=400,
            estimate=1.6,
            lower_ci=1.0,
            upper_ci=2.2,
            ci_units=0.95,
        ),
    ]
    return SimpleNamespace(
        assessment=assessment,
        study=study,
        single_study=single_study,
        metric=metric,
        inclusion=inclusion,
        exclusion=exclusion,
        factor=factor,
        protocol=protocol,
        result=result,
        singles=singles,
    )
