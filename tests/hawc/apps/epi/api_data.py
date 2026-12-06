from types import SimpleNamespace

from model_bakery import baker

from hawc.apps.epi import constants


def build_unpublished(assessment, country) -> SimpleNamespace:
    """A minimal object graph (with a result) in an unpublished study."""
    study = baker.make(
        "study.Study",
        assessment=assessment,
        epi=True,
        published=False,
        short_citation="Unpublished et al. 2021",
    )
    study_population = baker.make(
        "epi.StudyPopulation",
        study=study,
        name="Unpublished population",
        design=constants.Design.CO,
        countries=[country],
    )
    outcome = baker.make(
        "epi.Outcome",
        assessment=assessment,
        study_population=study_population,
        name="Unpublished outcome",
        diagnostic=constants.Diagnostic.MR,
    )
    comparison_set = baker.make(
        "epi.ComparisonSet",
        study_population=study_population,
        outcome=None,
        name="Unpublished set",
    )
    group = baker.make(
        "epi.Group",
        comparison_set=comparison_set,
        group_id=0,
        name="Unpublished group",
        sex=constants.Sex.B,
    )
    metric = baker.make("epi.ResultMetric", metric="Unpublished metric", abbreviation="UM")
    result = baker.make(
        "epi.Result",
        outcome=outcome,
        comparison_set=comparison_set,
        name="Unpublished result",
        metric=metric,
        dose_response=constants.DoseResponse.MON,
        statistical_power=constants.StatisticalPower.NR,
        estimate_type=constants.EstimateType.MEAN,
        variance_type=constants.VarianceType.SD,
    )
    group_result = baker.make(
        "epi.GroupResult",
        result=result,
        group=group,
        main_finding_support=constants.MainFinding.S,
        p_value_qualifier=constants.PValueQualifier.EQ,
    )
    return SimpleNamespace(
        study=study,
        study_population=study_population,
        outcome=outcome,
        comparison_set=comparison_set,
        group=group,
        result=result,
        group_result=group_result,
    )


def study_population_payload(data, **kw) -> dict:
    return {
        "study": data.study.id,
        "name": "New population",
        "design": "CO",
        "countries": [data.country.code],
        "age_profile": "Adults",
        "source": "Registry",
        "region": "Midwest",
        **kw,
    }


def exposure_payload(data, **kw) -> dict:
    return {
        "study_population": data.study_population.id,
        "name": "New exposure",
        "metric": "Concentration",
        "metric_units": data.units.name,
        "metric_description": "Description",
        "analytical_method": "LC-MS",
        "dtxsid": data.dsstox.dtxsid,
        "central_tendencies": [
            {"estimate": 2.5, "estimate_type": "mean", "variance_type": "SD", "variance": 0.5}
        ],
        **kw,
    }


def outcome_payload(data, **kw) -> dict:
    return {
        "name": "New outcome",
        "assessment": data.assessment.id,
        "study_population": data.study_population.id,
        "diagnostic": "medical records",
        "diagnostic_description": "Description",
        "system": "Cardiovascular",
        **kw,
    }


def result_payload(data, **kw) -> dict:
    return {
        "name": "New result",
        "outcome": data.outcome.id,
        "comparison_set": data.comparison_set.id,
        "metric": data.metric.id,
        "dose_response": "monotonic",
        "statistical_power": "not reported or calculated",
        "estimate_type": "mean",
        "variance_type": "SD",
        **kw,
    }


def comparison_set_payload(data, **kw) -> dict:
    return {"name": "New set", "study_population": data.study_population.id, **kw}


def group_payload(data, **kw) -> dict:
    return {
        "name": "New group",
        "group_id": 5,
        "sex": "B",
        "ethnicities": [],
        "comparison_set": data.comparison_set.id,
        **kw,
    }


def group_result_payload(data, **kw) -> dict:
    return {
        "result": data.result.id,
        "group": data.group_1.id,
        "main_finding_support": "supportive",
        **kw,
    }


def numerical_description_payload(data, **kw) -> dict:
    return {
        "group": data.group_2.id,
        "description": "Weight",
        "mean_type": "mean",
        "variance_type": "SD",
        "lower_type": "lower limit",
        "upper_type": "upper limit",
        **kw,
    }
