from types import SimpleNamespace

from model_bakery import baker

from hawc.apps.epiv2 import constants


def build_epiv2_data(assessment=None, study=None) -> SimpleNamespace:
    """Build a small, complete epidemiology v2 object graph.

    A published study with a single design (study population), chemical, exposure, exposure level,
    outcome, adjustment factor and data extraction. Not a fixture, so that other apps can reuse it.

    Args:
        assessment: an existing assessment to create the study in; one is created if not provided
        study: an existing study to add the design to; if provided, a study is not created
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
    dsstox = baker.make(
        "assessment.DSSTox",
        dtxsid="DTXSID7020182",
        content={"preferredName": "Bisphenol A", "casrn": "80-05-7"},
    )
    design = baker.make(
        "epiv2.Design",
        study=study,
        summary="Population 1",
        study_name="Study 1",
        study_design=constants.StudyDesign.CO,
        source=constants.Source.GP,
        age_profile=[constants.AgeProfile.AD, constants.AgeProfile.CH],
        age_description="18-65",
        sex=constants.Sex.BOTH,
        race="all",
        participant_n=100,
        years_enrolled="2000-2010",
        years_followup="10",
        countries=[country],
        region="Midwest",
        criteria="",
        susceptibility="",
        comments="",
    )
    chemical = baker.make("epiv2.Chemical", design=design, name="BPA", dsstox=dsstox)
    exposure = baker.make(
        "epiv2.Exposure",
        design=design,
        name="Exposure 1",
        measurement_type=[constants.MeasurementType.BM.value, "custom type"],
        biomonitoring_matrix=constants.BiomonitoringMatrix.UR,
        biomonitoring_source=constants.BiomonitoringSource.PT,
        measurement_timing="baseline",
        exposure_route=constants.ExposureRoute.OR,
        measurement_method="LC-MS",
        comments="",
    )
    exposure_level = baker.make(
        "epiv2.ExposureLevel",
        design=design,
        name="Level 1",
        chemical=chemical,
        exposure_measurement=exposure,
        sub_population="",
        median=1.5,
        mean=None,
        variance=0.2,
        variance_type=constants.VarianceType.SD,
        units="ng/mL",
        ci_lcl="1",
        ci_ucl="2",
        ci_type=constants.ConfidenceIntervalType.P95,
        percentile_25="",
        percentile_75="",
        negligible_exposure="",
        data_location="",
        comments="",
    )
    outcome = baker.make(
        "epiv2.Outcome",
        design=design,
        system=constants.HealthOutcomeSystem.CV,
        effect="Blood pressure",
        effect_detail="",
        endpoint="Systolic",
        comments="",
    )
    factors = baker.make(
        "epiv2.AdjustmentFactor",
        design=design,
        name="Set A",
        description="age, sex",
        comments="",
    )
    data_extraction = baker.make(
        "epiv2.DataExtraction",
        design=design,
        outcome=outcome,
        exposure_level=exposure_level,
        factors=factors,
        sub_population="",
        outcome_measurement_timing="",
        effect_estimate_type="Odds Ratio (OR)",
        effect_estimate=1.2,
        ci_lcl=1.0,
        ci_ucl=1.5,
        ci_type=constants.ConfidenceIntervalType.P95,
        units="",
        variance_type=constants.VarianceType.NA,
        variance=None,
        n=50,
        p_value="0.01",
        significant=constants.Significant.YES,
        group="",
        exposure_rank=1,
        exposure_transform="",
        outcome_transform="",
        confidence="",
        data_location="",
        effect_description="",
        statistical_method="",
        adverse_direction=constants.AdverseDirection.UP,
        comments="",
    )
    return SimpleNamespace(
        assessment=assessment,
        study=study,
        country=country,
        dsstox=dsstox,
        design=design,
        chemical=chemical,
        exposure=exposure,
        exposure_level=exposure_level,
        outcome=outcome,
        factors=factors,
        data_extraction=data_extraction,
    )


def form_data(epiv2_data, kind: str, prefix: str = "new", **kw) -> dict:
    """Valid form post data for a design child form; keys are prefixed as the form expects.

    Args:
        epiv2_data: an object from `build_epiv2_data`
        kind: one of chemical, exposure, exposurelevel, outcome, adjustmentfactor, dataextraction
        prefix: "new" for a new instance, or the id of an existing instance
        **kw: values which override defaults
    """
    d = epiv2_data
    defaults = {
        "chemical": {"name": "Chemical", "dsstox": d.dsstox.dtxsid},
        "exposure": {
            "name": "Exposure",
            "measurement_type_0": ["Air"],
            "measurement_type_1": "",
            "exposure_route": constants.ExposureRoute.UNKNOWN,
        },
        "exposurelevel": {
            "name": "Level",
            "chemical": d.chemical.id,
            "exposure_measurement": d.exposure.id,
            "variance_type": constants.VarianceType.NA,
            "ci_type": constants.ConfidenceIntervalType.NA,
        },
        "outcome": {"system": constants.HealthOutcomeSystem.CV, "effect": "E", "endpoint": "End"},
        "adjustmentfactor": {"name": "Factor", "description": "age"},
        "dataextraction": {
            "outcome": d.outcome.id,
            "exposure_level": d.exposure_level.id,
            "effect_estimate": 1.5,
            "variance_type": constants.VarianceType.NA,
            "ci_type": constants.ConfidenceIntervalType.NA,
            "significant": constants.Significant.NR,
            "exposure_rank": 0,
            "adverse_direction": constants.AdverseDirection.UNSPECIFIED,
        },
    }[kind]
    return {f"{kind}-{prefix}-{k}": v for k, v in {**defaults, **kw}.items()}


def design_form_data(epiv2_data, **kw) -> dict:
    """Valid post data for a design form, which is not prefixed."""
    data = {
        "summary": "Population",
        "study_design": constants.StudyDesign.CO,
        "source": constants.Source.GP,
        "age_profile": [constants.AgeProfile.AD],
        "sex": constants.Sex.BOTH,
        "participant_n": 10,
        "countries": [epiv2_data.country.id],
    }
    data.update(kw)
    return data


def api_payload(epiv2_data, kind: str, **kw) -> dict:
    """Valid API create payload for a model; values in `kw` override defaults.

    Args:
        epiv2_data: an object from `build_epiv2_data`
        kind: one of design, chemical, exposure, exposure-level, outcome, adjustment-factor,
            data-extraction (the same as the API basename)
    """
    d = epiv2_data
    design = {"design": d.design.id}
    data = {
        "design": {
            "study_id": d.study.id,
            "summary": "API population",
            "study_design": "CC",
            "source": "GP",
            "age_profile": ["AD"],
            "sex": "B",
            "participant_n": 10,
            "countries": [d.country.code],
        },
        "chemical": {**design, "name": "API chemical", "dsstox_id": d.dsstox.dtxsid},
        "exposure": {
            **design,
            "name": "API exposure",
            "measurement_type": ["Air"],
            "exposure_route": "IH",
            "biomonitoring_matrix": "",
            "biomonitoring_source": "",
        },
        "exposure-level": {
            **design,
            "name": "API level",
            "chemical_id": d.chemical.id,
            "exposure_measurement_id": d.exposure.id,
            "variance_type": 0,
            "ci_type": "NA",
        },
        "outcome": {**design, "system": "CV", "effect": "API effect", "endpoint": "API endpoint"},
        "adjustment-factor": {**design, "name": "API factor", "description": "age"},
        "data-extraction": {
            **design,
            "outcome_id": d.outcome.id,
            "exposure_level_id": d.exposure_level.id,
            "effect_estimate": 2.5,
            "ci_type": "P95",
            "variance_type": 0,
            "significant": "Yes",
            "adverse_direction": "unspecified",
        },
    }[kind]
    return {**data, **kw}
