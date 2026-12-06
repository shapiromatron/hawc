from types import SimpleNamespace

from model_bakery import baker

from hawc.apps.epi import constants


def build_epi_data(assessment=None, study=None) -> SimpleNamespace:
    """Build a small, complete epidemiology object graph.

    A published study with a cohort study population (with criteria and a country), an exposure
    (with a central tendency), an outcome, a study-population level comparison set with two groups
    (with numerical descriptions), and a result with an adjustment factor and results for each
    group. Not a fixture, so that other apps can reuse it.

    Args:
        assessment: an existing assessment to create the study in; one is created if not provided
        study: an existing study to add the study population to; if provided, a study is not
            created
    """
    if study is not None:
        assessment = study.assessment
    assessment = assessment or baker.make("assessment.Assessment")
    study = study or baker.make(
        "study.Study",
        assessment=assessment,
        epi=True,
        published=True,
        short_citation="Foo et al. 2020",
    )

    country = baker.make("epi.Country", code="US", name="United States")
    ethnicity = baker.make("epi.Ethnicity", name="Ethnicity 1")
    study_population = baker.make(
        "epi.StudyPopulation",
        study=study,
        name="Population 1",
        design=constants.Design.CO,
        age_profile="Adults",
        source="Registry",
        region="Midwest",
        countries=[country],
        eligible_n=300,
        invited_n=200,
        participant_n=100,
        comments="",
    )
    inclusion = baker.make("epi.Criteria", assessment=assessment, description="Adult")
    exclusion = baker.make("epi.Criteria", assessment=assessment, description="Pregnant")
    confounding = baker.make("epi.Criteria", assessment=assessment, description="Smoking")
    for criteria, criteria_type in [
        (inclusion, constants.CriteriaType.I),
        (exclusion, constants.CriteriaType.E),
        (confounding, constants.CriteriaType.C),
    ]:
        baker.make(
            "epi.StudyPopulationCriteria",
            study_population=study_population,
            criteria=criteria,
            criteria_type=criteria_type,
        )

    dsstox = baker.make(
        "assessment.DSSTox",
        dtxsid="DTXSID7020182",
        content={"preferredName": "Bisphenol A", "casrn": "80-05-7"},
    )
    units = baker.make("assessment.DoseUnits", name="ng/mL")
    exposure = baker.make(
        "epi.Exposure",
        study_population=study_population,
        name="Exposure 1",
        dtxsid=dsstox,
        inhalation=False,
        dermal=False,
        oral=True,
        in_utero=False,
        iv=False,
        unknown_route=False,
        measured="Urine",
        metric="Concentration",
        metric_units=units,
        metric_description="",
        analytical_method="LC-MS",
        sampling_period="",
        age_of_exposure="",
        duration="",
        exposure_distribution="",
        n=100,
        description="",
    )
    central_tendency = baker.make(
        "epi.CentralTendency",
        exposure=exposure,
        estimate=1.5,
        estimate_type=constants.EstimateType.MEAN,
        variance=0.2,
        variance_type=constants.VarianceType.SD,
        lower_ci=1.0,
        upper_ci=2.0,
        lower_range=None,
        upper_range=None,
        description="",
    )

    outcome = baker.make(
        "epi.Outcome",
        assessment=assessment,
        study_population=study_population,
        name="Outcome 1",
        system="Cardiovascular",
        effect="Blood pressure",
        effect_subtype="Systolic",
        diagnostic=constants.Diagnostic.MR,
        diagnostic_description="",
        outcome_n=90,
        age_of_measurement="Adults",
        summary="",
    )

    comparison_set = baker.make(
        "epi.ComparisonSet",
        study_population=study_population,
        outcome=None,
        name="Comparison set 1",
        exposure=exposure,
        description="",
    )
    group_1 = baker.make(
        "epi.Group",
        comparison_set=comparison_set,
        group_id=0,
        name="Low",
        numeric=1,
        comparative_name="Q1",
        sex=constants.Sex.B,
        eligible_n=None,
        invited_n=None,
        participant_n=50,
        isControl=True,
        comments="",
        ethnicities=[ethnicity],
    )
    group_2 = baker.make(
        "epi.Group",
        comparison_set=comparison_set,
        group_id=1,
        name="High",
        numeric=2,
        comparative_name="Q2",
        sex=constants.Sex.B,
        eligible_n=None,
        invited_n=None,
        participant_n=50,
        isControl=False,
        comments="",
    )
    description = baker.make(
        "epi.GroupNumericalDescriptions",
        group=group_1,
        description="Age",
        mean=40.0,
        mean_type=constants.GroupMeanType.MEAN,
        is_calculated=False,
        variance=5.0,
        variance_type=constants.GroupVarianceType.SD,
        lower=None,
        lower_type=constants.LowerLimit.NONE,
        upper=None,
        upper_type=constants.UpperLimit.NONE,
    )

    metric = baker.make(
        "epi.ResultMetric",
        metric="Odds Ratio (test)",
        abbreviation="OR",
        isLog=True,
        showForestPlot=True,
        reference_value=1,
        order=1,
    )
    adjustment_factor = baker.make("epi.AdjustmentFactor", assessment=assessment, description="Age")
    effect_tag = baker.make("assessment.EffectTag", name="Tag 1", slug="tag-1")
    result = baker.make(
        "epi.Result",
        outcome=outcome,
        comparison_set=comparison_set,
        name="Result 1",
        metric=metric,
        metric_description="",
        metric_units="",
        data_location="Table 1",
        population_description="",
        dose_response=constants.DoseResponse.MON,
        dose_response_details="",
        prevalence_incidence="",
        statistical_power=constants.StatisticalPower.NR,
        statistical_power_details="",
        statistical_test_results="",
        trend_test="",
        estimate_type=constants.EstimateType.MEAN,
        variance_type=constants.VarianceType.SD,
        ci_units=0.95,
        comments="",
        resulttags=[effect_tag],
    )
    result_factor = baker.make(
        "epi.ResultAdjustmentFactor",
        result=result,
        adjustment_factor=adjustment_factor,
        included_in_final_model=True,
    )
    group_results = [
        baker.make(
            "epi.GroupResult",
            result=result,
            group=group,
            n=50,
            estimate=estimate,
            variance=0.1,
            lower_ci=estimate - 0.5,
            upper_ci=estimate + 0.5,
            lower_range=None,
            upper_range=None,
            p_value_qualifier=constants.PValueQualifier.EQ,
            p_value=0.05,
            is_main_finding=is_main_finding,
            main_finding_support=constants.MainFinding.S,
        )
        for group, estimate, is_main_finding in [(group_1, 1.0, False), (group_2, 2.0, True)]
    ]

    return SimpleNamespace(
        assessment=assessment,
        study=study,
        country=country,
        ethnicity=ethnicity,
        study_population=study_population,
        inclusion=inclusion,
        exclusion=exclusion,
        confounding=confounding,
        dsstox=dsstox,
        units=units,
        exposure=exposure,
        central_tendency=central_tendency,
        outcome=outcome,
        comparison_set=comparison_set,
        group_1=group_1,
        group_2=group_2,
        description=description,
        metric=metric,
        adjustment_factor=adjustment_factor,
        effect_tag=effect_tag,
        result=result,
        result_factor=result_factor,
        group_results=group_results,
    )
