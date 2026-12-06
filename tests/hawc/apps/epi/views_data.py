"""Valid POST payload builders for the epi views."""

from hawc.apps.epi import constants


def formset_data(rows: list[dict], prefix: str = "form", initial: int = 0) -> dict:
    """Build model formset management data and fields from a list of row dictionaries."""
    data = {
        f"{prefix}-TOTAL_FORMS": str(len(rows)),
        f"{prefix}-INITIAL_FORMS": str(initial),
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
    }
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"{prefix}-{i}-{key}"] = value
    return data


def criteria_data(**kw) -> dict:
    return {"description": "New criteria", **kw}


def adjustment_factor_data(**kw) -> dict:
    return {"description": "New factor", **kw}


def study_population_data(d, **kw) -> dict:
    data = {
        "name": "New population",
        "design": constants.Design.CO,
        "age_profile": "Adults",
        "source": "Registry",
        "countries": [d.country.id],
        "region": "",
        "state": "",
        "eligible_n": "",
        "invited_n": "",
        "participant_n": "10",
        "inclusion_criteria": [d.inclusion.id],
        "exclusion_criteria": [d.exclusion.id],
        "confounding_criteria": [d.confounding.id],
        "comments": "",
    }
    data.update(kw)
    return data


def central_tendency_row(**kw) -> dict:
    row = {
        "estimate": "2.5",
        "estimate_type": constants.EstimateType.MEAN,
        "variance": "",
        "variance_type": constants.VarianceType.NONE,
        "lower_ci": "",
        "upper_ci": "",
        "lower_range": "",
        "upper_range": "",
        "description": "",
    }
    row.update(kw)
    return row


def exposure_data(d, rows: list[dict] | None = None, initial: int = 0, **kw) -> dict:
    data = {
        "name": "New exposure",
        "dtxsid": d.dsstox.pk,
        "oral": "on",
        "measured": "Urine",
        "metric": "Concentration",
        "metric_units": d.units.id,
        "metric_description": "Concentration in urine",
        "analytical_method": "LC-MS",
        "sampling_period": "",
        "age_of_exposure": "",
        "duration": "",
        "exposure_distribution": "",
        "n": "100",
        "description": "",
    }
    data.update(kw)
    data.update(
        formset_data(rows if rows is not None else [central_tendency_row()], initial=initial)
    )
    return data


def outcome_data(d, **kw) -> dict:
    data = {
        "name": "New outcome",
        "effects": [d.effect_tag.id],
        "system": "Cardiovascular",
        "effect": "Blood pressure",
        "effect_subtype": "",
        "diagnostic": constants.Diagnostic.MR,
        "diagnostic_description": "Measured",
        "outcome_n": "90",
        "age_of_measurement": "Adults",
        "summary": "",
    }
    data.update(kw)
    return data


def group_row(**kw) -> dict:
    row = {
        "name": "Group A",
        "numeric": "1",
        "comparative_name": "Q1",
        "sex": constants.Sex.B,
        "eligible_n": "",
        "invited_n": "",
        "participant_n": "25",
        "isControl": "True",
        "comments": "",
    }
    row.update(kw)
    return row


def blank_group_row() -> dict:
    """An unchanged (all defaults) group row."""
    return {"sex": constants.Sex.U}


def comparison_set_data(d, rows: list[dict] | None = None, initial: int = 0, **kw) -> dict:
    data = {"name": "New set", "exposure": d.exposure.id, "description": ""}
    data.update(kw)
    if rows is None:
        rows = [group_row(), group_row(name="Group B", numeric="2", isControl="False")]
    data.update(formset_data(rows, initial=initial))
    return data


def group_data(d, **kw) -> dict:
    data = group_row(ethnicities=[d.ethnicity.id])
    data.update(kw)
    return data


def description_row(**kw) -> dict:
    row = {
        "description": "Weight",
        "mean": "70",
        "mean_type": constants.GroupMeanType.MEAN,
        "variance": "",
        "variance_type": constants.GroupVarianceType.NONE,
        "lower": "",
        "lower_type": constants.LowerLimit.NONE,
        "upper": "",
        "upper_type": constants.UpperLimit.NONE,
    }
    row.update(kw)
    return row


def group_update_data(d, rows: list[dict] | None = None, initial: int = 0, **kw) -> dict:
    data = group_data(d, **kw)
    if rows is None:
        rows = [description_row()]
    data.update(formset_data(rows, initial=initial))
    return data


def group_result_row(group, **kw) -> dict:
    row = {
        "group": group.id,
        "n": "50",
        "estimate": "1.2",
        "variance": "",
        "lower_ci": "",
        "upper_ci": "",
        "lower_range": "",
        "upper_range": "",
        "p_value_qualifier": constants.PValueQualifier.EQ,
        "p_value": "0.04",
        "main_finding_support": constants.MainFinding.S,
    }
    row.update(kw)
    return row


def result_data(d, rows: list[dict] | None = None, initial: int = 0, **kw) -> dict:
    data = {
        "name": "New result",
        "comparison_set": d.comparison_set.id,
        "metric": d.metric.id,
        "metric_description": "",
        "metric_units": "",
        "data_location": "Table 2",
        "population_description": "",
        "dose_response": constants.DoseResponse.NA,
        "dose_response_details": "",
        "prevalence_incidence": "",
        "statistical_power": constants.StatisticalPower.NR,
        "statistical_power_details": "",
        "statistical_test_results": "",
        "trend_test": "",
        "estimate_type": constants.EstimateType.MEAN,
        "variance_type": constants.VarianceType.NONE,
        "ci_units": "0.95",
        "comments": "",
        "resulttags": [d.effect_tag.id],
        "factors_applied": [d.adjustment_factor.id],
        "factors_considered": [],
    }
    data.update(kw)
    if rows is None:
        rows = [
            group_result_row(d.group_1),
            group_result_row(d.group_2, is_main_finding="on"),
        ]
    data.update(formset_data(rows, initial=initial))
    return data
