from types import SimpleNamespace

from model_bakery import baker

from hawc.apps.animal import constants as animal_constants
from hawc.apps.assessment.models import DoseUnits

DOSES = [0, 1, 10, 100, 1000]


def build_bmd_data(assessment=None) -> SimpleNamespace:
    """Build a bioassay object graph that can be modeled with BMDS.

    A published study with a single animal group dosed at five dose levels, and continuous,
    dichotomous, and non-modelable (not reported) endpoints. Not a fixture, so that other apps can
    reuse it.
    """
    assessment = assessment or baker.make("assessment.Assessment")
    study = baker.make(
        "study.Study",
        assessment=assessment,
        bioassay=True,
        published=True,
        short_citation="Foo et al. 2020",
    )
    experiment = baker.make("animal.Experiment", study=study)
    animal_group = baker.make("animal.AnimalGroup", experiment=experiment)
    # dose units are unique, so this builder can be called more than once
    dose_units = DoseUnits.objects.get_or_create(name="mg/kg-day")[0]
    other_units = DoseUnits.objects.get_or_create(name="ppm")[0]
    regime = baker.make("animal.DosingRegime", dosed_animals=animal_group)
    animal_group.dosing_regime = regime
    animal_group.save()
    for units in (dose_units, other_units):
        for group_id, dose in enumerate(DOSES):
            baker.make(
                "animal.DoseGroup",
                dose_regime=regime,
                dose_units=units,
                dose_group_id=group_id,
                dose=dose,
            )

    def make_endpoint(name, data_type, groups):
        endpoint = baker.make(
            "animal.Endpoint",
            assessment=assessment,
            animal_group=animal_group,
            name=name,
            data_type=data_type,
        )
        for group_id, values in enumerate(groups):
            baker.make("animal.EndpointGroup", endpoint=endpoint, dose_group_id=group_id, **values)
        return endpoint

    continuous = make_endpoint(
        "Continuous",
        animal_constants.DataType.CONTINUOUS,
        [
            dict(n=10, response=r, variance=v, incidence=None)
            for r, v in [(10, 2), (11, 2), (14, 2.5), (20, 3), (30, 4)]
        ],
    )
    dichotomous = make_endpoint(
        "Dichotomous",
        animal_constants.DataType.DICHOTOMOUS,
        [dict(n=10, incidence=i, response=None, variance=None) for i in [0, 1, 3, 6, 9]],
    )
    dichotomous_cancer = make_endpoint(
        "Dichotomous cancer",
        animal_constants.DataType.DICHOTOMOUS_CANCER,
        [dict(n=10, incidence=i, response=None, variance=None) for i in [0, 1, 3, 6, 9]],
    )
    not_reported = make_endpoint(
        "Not reported",
        animal_constants.DataType.NR,
        [dict(n=10, incidence=None, response=None, variance=None) for _ in DOSES],
    )
    # data are not reported for the highest dose group
    partial = make_endpoint(
        "Partial",
        animal_constants.DataType.DICHOTOMOUS,
        [dict(n=10, incidence=i, response=None, variance=None) for i in [0, 1, 3, 6]]
        + [dict(n=None, incidence=None, response=None, variance=None)],
    )

    return SimpleNamespace(
        assessment=assessment,
        study=study,
        experiment=experiment,
        animal_group=animal_group,
        dose_units=dose_units,
        other_units=other_units,
        continuous=continuous,
        dichotomous=dichotomous,
        dichotomous_cancer=dichotomous_cancer,
        not_reported=not_reported,
        partial=partial,
    )
