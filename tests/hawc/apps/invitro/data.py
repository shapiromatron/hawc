from types import SimpleNamespace

from model_bakery import baker

from hawc.apps.invitro import constants, models


def build_invitro_data(assessment=None, published: bool = True, **study_kwargs) -> SimpleNamespace:
    """Build a small, complete in vitro object graph.

    Creates a study with a chemical, cell type, experiment, endpoint category and one endpoint
    with three dose-groups and a benchmark. Not a fixture, so that other apps can reuse it.
    """
    assessment = assessment or baker.make("assessment.Assessment")
    study = baker.make(
        "study.Study",
        assessment=assessment,
        in_vitro=True,
        published=published,
        short_citation=study_kwargs.pop("short_citation", "Foo et al. 2020"),
        **study_kwargs,
    )
    dose_units = baker.make("assessment.DoseUnits", name=f"uM-{study.id}")
    effect_tag = baker.make("assessment.EffectTag", name=f"tag-{study.id}", slug=f"tag-{study.id}")
    # content is required, otherwise saving attempts a network lookup
    dtxsid = baker.make(
        "assessment.DSSTox",
        dtxsid=f"DTXSID{study.id}",
        content={"preferredName": "Bisphenol A", "casrn": "80-05-7"},
    )
    chemical = baker.make(
        "invitro.IVChemical",
        study=study,
        name="Bisphenol A",
        cas="80-05-7",
        dtxsid=dtxsid,
        source="Sigma",
        purity=">99%",
    )
    cell_type = baker.make(
        "invitro.IVCellType",
        study=study,
        species="human",
        strain="not applicable",
        sex=constants.Sex.F,
        cell_type="HeLa",
        culture_type=constants.CultureType.IM,
        tissue="cervix",
        source="ATCC",
    )
    experiment = baker.make(
        "invitro.IVExperiment",
        study=study,
        name="Experiment 1",
        cell_type=cell_type,
        transfection="not applicable",
        metabolic_activation=constants.MetabolicActivation.WO,
        serum="10% FBS",
        has_vehicle_control=True,
        vehicle_control="DMSO",
        dose_units=dose_units,
    )
    category = models.IVEndpointCategory.create_tag(assessment.id, name="Category 1")
    endpoint = baker.make(
        "invitro.IVEndpoint",
        assessment=assessment,
        experiment=experiment,
        chemical=chemical,
        category=category,
        name="Endpoint 1",
        assay_type="ELISA",
        short_description="cell viability",
        effect="viability",
        response_units="% control",
        data_type=constants.DataType.CONTINUOUS,
        variance_type=constants.VarianceType.SD,
        NOEL=0,
        LOEL=1,
        additional_fields="{}",
    )
    endpoint.effects.add(effect_tag)
    groups = [
        baker.make(
            "invitro.IVEndpointGroup",
            endpoint=endpoint,
            dose_group_id=idx,
            dose=dose,
            n=6,
            response=response,
            variance=variance,
            difference_control=difference_control,
            significant_control=significant,
            cytotoxicity_observed=None,
            precipitation_observed=None,
        )
        for idx, (dose, response, variance, difference_control, significant) in enumerate(
            [
                (0.0, 100.0, 10.0, constants.DifferenceControl.NC, constants.Significance.NR),
                (10.0, 80.0, 8.0, constants.DifferenceControl.D, constants.Significance.NS),
                (100.0, 50.0, 5.0, constants.DifferenceControl.D, constants.Significance.SI),
            ]
        )
    ]
    benchmark = baker.make("invitro.IVBenchmark", endpoint=endpoint, benchmark="IC50", value=68.4)
    return SimpleNamespace(
        assessment=assessment,
        study=study,
        dose_units=dose_units,
        effect_tag=effect_tag,
        dtxsid=dtxsid,
        chemical=chemical,
        cell_type=cell_type,
        experiment=experiment,
        category=category,
        endpoint=endpoint,
        groups=groups,
        benchmark=benchmark,
    )
