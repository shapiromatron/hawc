from types import SimpleNamespace

import pytest
from model_bakery import baker
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from hawc.apps.epi import constants, models, serializers


def _request(data=None, query: str = "") -> Request:
    raw = APIRequestFactory().patch(f"/{query}", data or {}, format="json")
    return Request(raw, parsers=[JSONParser()])


@pytest.fixture
def other(epi_data):
    """A minimal result and group in a different assessment."""
    study = baker.make("study.Study", epi=True)
    population = baker.make("epi.StudyPopulation", study=study, design=constants.Design.CO)
    outcome = baker.make("epi.Outcome", assessment=study.assessment, study_population=population)
    comparison_set = baker.make("epi.ComparisonSet", study_population=population, outcome=None)
    exposure = baker.make("epi.Exposure", study_population=population)
    return SimpleNamespace(
        study=study,
        population=population,
        outcome=outcome,
        exposure=exposure,
        comparison_set=comparison_set,
        group=baker.make("epi.Group", comparison_set=comparison_set, group_id=0),
        result=baker.make("epi.Result", outcome=outcome, comparison_set=comparison_set),
    )


@pytest.mark.django_db
class TestSimpleSerializers:
    def test_read(self, epi_data):
        assert serializers.CountrySerializer(epi_data.country).data == {
            "name": "United States",
            "id": epi_data.country.id,
        }
        assert serializers.EthnicitySerializer(epi_data.ethnicity).data == {
            "id": epi_data.ethnicity.id,
            "name": "Ethnicity 1",
        }
        assert serializers.ResultMetricSerializer(epi_data.metric).data["abbreviation"] == "OR"
        data = serializers.AdjustmentFactorSerializer(epi_data.adjustment_factor).data
        assert data["description"] == "Age"
        assert serializers.ExposureLinkSerializer(epi_data.exposure).data == {
            "id": epi_data.exposure.id,
            "name": "Exposure 1",
            "url": epi_data.exposure.get_absolute_url(),
        }
        assert serializers.OutcomeLinkSerializer(epi_data.outcome).data["url"] == (
            epi_data.outcome.get_absolute_url()
        )
        assert serializers.ComparisonSetLinkSerializer(epi_data.comparison_set).data["url"] == (
            epi_data.comparison_set.get_absolute_url()
        )

    def test_study_population_criteria(self, epi_data):
        spc = epi_data.study_population.spcriteria.get(criteria=epi_data.exclusion)
        assert serializers.StudyPopulationCriteriaSerializer(spc).data == {
            "id": epi_data.exclusion.id,
            "description": "Pregnant",
            "criteria_type": "Exclusion",
        }

    def test_simple_association_serializers(self, epi_data):
        data = serializers.SimpleResultAdjustmentFactorSerializer(epi_data.result_factor).data
        assert data["included_in_final_model"] is True
        assert data["adjustment_factor"] == epi_data.adjustment_factor.id
        data = serializers.ResultAdjustmentFactorSerializer(epi_data.result_factor).data
        assert data == {
            "id": epi_data.adjustment_factor.id,
            "description": "Age",
            "included_in_final_model": True,
        }
        spc = epi_data.study_population.spcriteria.first()
        data = serializers.SimpleStudyPopulationCriteriaSerializer(spc).data
        assert data["criteria"] == spc.criteria_id

    def test_group_numerical_descriptions(self, epi_data):
        data = serializers.GroupNumericalDescriptionsSerializer(epi_data.description).data
        assert data["mean_type"] == "mean"
        assert data["variance_type"] == "SD"
        assert data["lower_type"] == "---"
        assert data["upper_type"] == "---"

        payload = {
            "group": epi_data.group_2.id,
            "description": "Weight",
            "mean": 70,
            "mean_type": "median",
            "variance_type": "GSD",
            "lower_type": "---",
            "upper_type": "---",
        }
        serializer = serializers.GroupNumericalDescriptionsSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        obj = serializer.save()
        assert obj.mean_type == constants.GroupMeanType.MEDIAN
        assert obj.variance_type == constants.GroupVarianceType.GSD

    def test_central_tendency(self, epi_data):
        data = serializers.CentralTendencySerializer(epi_data.central_tendency).data
        assert data["estimate_type"] == "mean"
        assert data["variance_type"] == "SD"
        assert data["lower_bound_interval"] == 1.0
        assert data["upper_bound_interval"] == 2.0

        payload = {
            "exposure": epi_data.exposure.id,
            "estimate": 5,
            "estimate_type": "median",
            "variance_type": "SEM",
            "lower_range": 1,
            "upper_range": 9,
        }
        serializer = serializers.CentralTendencySerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        obj = serializer.save()
        assert obj.estimate_type == constants.EstimateType.MEDIAN
        assert obj.variance_type == constants.VarianceType.SEM
        data = serializers.CentralTendencySerializer(obj).data
        assert data["lower_bound_interval"] == 1.0
        assert data["upper_bound_interval"] == 9.0

        serializer = serializers.CentralTendencySerializer(data={**payload, "estimate_type": "bad"})
        assert not serializer.is_valid()
        assert "estimate_type" in serializer.errors


@pytest.mark.django_db
class TestStudyPopulationCountrySerializer:
    def test_valid(self, epi_data):
        field = serializers.StudyPopulationCountrySerializer()
        assert field.to_internal_value("US") == epi_data.country

    @pytest.mark.parametrize(
        ("value", "message"),
        [
            (1, "'1' must be a string."),
            (None, "'None' must be a string."),
            ({"code": "US"}, "must be a string."),
            ("ZZ", "'ZZ' is not a country."),
        ],
    )
    def test_invalid(self, value, message):
        with pytest.raises(ValidationError) as exc:
            serializers.StudyPopulationCountrySerializer().to_internal_value(value)
        assert message in str(exc.value)


@pytest.mark.django_db
class TestCriteriaSerializer:
    def test_get_or_create(self, epi_data):
        payload = {"assessment": epi_data.assessment.id, "description": "Brand new"}
        serializer = serializers.CriteriaSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        created = serializer.save()
        assert created.description == "Brand new"

        # same payload returns the existing object rather than failing unique validation
        serializer = serializers.CriteriaSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save() == created
        assert (
            models.Criteria.objects.filter(
                assessment=epi_data.assessment, description="Brand new"
            ).count()
            == 1
        )


@pytest.mark.django_db
class TestStudyPopulationSerializer:
    def _payload(self, epi_data, **kw):
        data = {
            "study": epi_data.study.id,
            "name": "New population",
            "design": "Case-control",
            "countries": ["US"],
        }
        data.update(kw)
        return data

    def test_read(self, epi_data):
        data = serializers.StudyPopulationSerializer(epi_data.study_population).data
        assert data["name"] == "Population 1"
        assert data["design"] == "Cohort"
        assert data["study"]["id"] == epi_data.study.id
        assert data["study"]["short_citation"] == "Foo et al. 2020"
        assert data["countries"] == [{"code": "US", "name": "United States"}]
        assert {(c["description"], c["criteria_type"]) for c in data["criteria"]} == {
            ("Adult", "Inclusion"),
            ("Pregnant", "Exclusion"),
            ("Smoking", "Confounding"),
        }
        assert [o["id"] for o in data["outcomes"]] == [epi_data.outcome.id]
        assert [e["name"] for e in data["exposures"]] == ["Exposure 1"]
        assert [c["id"] for c in data["comparison_sets"]] == [epi_data.comparison_set.id]
        assert data["can_create_sets"] is True
        assert data["url"] == epi_data.study_population.get_absolute_url()

    def test_create(self, epi_data):
        serializer = serializers.StudyPopulationSerializer(data=self._payload(epi_data))
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.study == epi_data.study
        assert instance.design == constants.Design.CC
        assert [c.code for c in instance.countries.all()] == ["US"]
        assert serializer.data["can_create_sets"] is False

    def test_create_without_countries(self, epi_data):
        serializer = serializers.StudyPopulationSerializer(
            data=self._payload(epi_data, countries=[])
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().countries.count() == 0

    def test_update_countries(self, epi_data):
        other_country = baker.make("epi.Country", code="XQ", name="Quuxland")
        serializer = serializers.StudyPopulationSerializer(
            epi_data.study_population,
            data={"name": "Renamed", "countries": ["XQ"]},
            partial=True,
        )
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.name == "Renamed"
        assert list(instance.countries.all()) == [other_country]

    def test_update_keeps_countries(self, epi_data):
        serializer = serializers.StudyPopulationSerializer(
            epi_data.study_population, data={"name": "Renamed"}, partial=True
        )
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.name == "Renamed"
        assert list(instance.countries.all()) == [epi_data.country]

    def test_id_lookup(self, epi_data):
        serializer = serializers.StudyPopulationSerializer(
            epi_data.study_population,
            data={"study": epi_data.study.id},
            partial=True,
        )
        assert serializer.is_valid(), serializer.errors

        serializer = serializers.StudyPopulationSerializer(data=self._payload(epi_data, study=-1))
        assert not serializer.is_valid()
        assert "study" in serializer.errors

    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"design": "bad"}, "design"),
            ({"countries": ["ZZ"]}, "countries"),
            ({"countries": [1]}, "countries"),
            ({"name": ""}, "name"),
        ],
    )
    def test_invalid(self, epi_data, overrides, field):
        serializer = serializers.StudyPopulationSerializer(
            data=self._payload(epi_data, **overrides)
        )
        assert not serializer.is_valid()
        assert field in serializer.errors


@pytest.mark.django_db
class TestExposureSerializers:
    def test_read(self, epi_data):
        data = serializers.ExposureSerializer(epi_data.exposure).data
        assert data["name"] == "Exposure 1"
        assert data["dtxsid"]["dtxsid"] == "DTXSID7020182"
        assert data["metric_units"]["name"] == "ng/mL"
        assert data["study_population"]["id"] == epi_data.study_population.id
        assert data["url"] == epi_data.exposure.get_absolute_url()
        assert len(data["central_tendencies"]) == 1
        assert data["central_tendencies"][0]["estimate_type"] == "mean"

    def test_id_lookup(self, epi_data):
        field = serializers.ExposureSerializer()
        assert field.to_internal_value(epi_data.exposure.id) == epi_data.exposure
        with pytest.raises(ValidationError):
            field.to_internal_value(-1)

    def test_write(self, epi_data):
        payload = {
            "study_population": epi_data.study_population.id,
            "dtxsid": epi_data.dsstox.dtxsid,
            "name": "Exposure 2",
            "metric": "Serum",
            "metric_description": "desc",
            "analytical_method": "ELISA",
            "metric_units": "ng/mL",
        }
        serializer = serializers.ExposureWriteSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.metric_units == epi_data.units
        assert instance.dtxsid == epi_data.dsstox
        assert serializer.data["central_tendencies"] == []

    def test_write_invalid_units(self, epi_data):
        payload = {
            "study_population": epi_data.study_population.id,
            "name": "Exposure 2",
            "metric": "Serum",
            "metric_description": "desc",
            "analytical_method": "ELISA",
            "metric_units": "not-a-unit",
        }
        serializer = serializers.ExposureWriteSerializer(data=payload)
        assert not serializer.is_valid()
        assert "metric_units" in serializer.errors


@pytest.mark.django_db
class TestGroupSerializer:
    def _payload(self, epi_data, **kw):
        data = {
            "comparison_set": epi_data.comparison_set.id,
            "group_id": 5,
            "name": "Very high",
            "sex": "Male",
            "ethnicities": ["Ethnicity 1"],
        }
        data.update(kw)
        return data

    def test_read(self, epi_data):
        data = serializers.GroupSerializer(epi_data.group_1).data
        assert data["sex"] == "Male and Female"
        assert data["ethnicities"] == [{"id": epi_data.ethnicity.id, "name": "Ethnicity 1"}]
        assert [d["description"] for d in data["descriptions"]] == ["Age"]
        assert data["descriptions"][0]["mean_type"] == "mean"
        assert data["url"] == epi_data.group_1.get_absolute_url()

        data = serializers.GroupSerializer(epi_data.group_2).data
        assert data["ethnicities"] == []
        assert data["descriptions"] == []

    def test_create(self, epi_data):
        serializer = serializers.GroupSerializer(data=self._payload(epi_data))
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.sex == constants.Sex.M
        assert list(instance.ethnicities.all()) == [epi_data.ethnicity]
        assert serializer.data["sex"] == "Male"

    def test_create_ethnicity_by_id(self, epi_data):
        serializer = serializers.GroupSerializer(
            data=self._payload(epi_data, ethnicities=[epi_data.ethnicity.id])
        )
        assert serializer.is_valid(), serializer.errors
        assert list(serializer.save().ethnicities.all()) == [epi_data.ethnicity]

    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"sex": "bad"}, "sex"),
            ({"ethnicities": ["Nope"]}, "ethnicities"),
            ({"ethnicities": "Ethnicity 1"}, "ethnicities"),
        ],
    )
    def test_invalid(self, epi_data, overrides, field):
        serializer = serializers.GroupSerializer(data=self._payload(epi_data, **overrides))
        assert not serializer.is_valid()
        assert field in serializer.errors

    def test_id_lookup(self, epi_data):
        field = serializers.GroupSerializer()
        assert field.to_internal_value(epi_data.group_1.id) == epi_data.group_1
        with pytest.raises(ValidationError):
            field.to_internal_value(-1)


@pytest.mark.django_db
class TestGroupResultSerializer:
    def _payload(self, result, group, **kw):
        data = {
            "result": result.id,
            "group": group.id,
            "main_finding_support": "supportive",
            "n": 10,
            "estimate": 1.2,
            "p_value_qualifier": "<",
            "p_value": 0.01,
        }
        data.update(kw)
        return data

    @pytest.fixture
    def new_group(self, epi_data):
        return baker.make(
            "epi.Group", comparison_set=epi_data.comparison_set, group_id=2, name="Highest"
        )

    def test_read(self, epi_data):
        data = serializers.GroupResultSerializer(epi_data.group_results[1]).data
        assert data["main_finding_support"] == "supportive"
        assert data["p_value_text"] == "0.05"
        assert data["p_value_qualifier_display"] == "="
        assert data["lower_bound_interval"] == 1.5
        assert data["upper_bound_interval"] == 2.5
        assert data["group"]["name"] == "High"

    def test_create(self, epi_data, new_group):
        serializer = serializers.GroupResultSerializer(
            data=self._payload(epi_data.result, new_group)
        )
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.group == new_group
        assert instance.result == epi_data.result
        assert serializer.data["p_value_text"] == "<0.01"

    def test_create_different_assessment(self, epi_data, other):
        # group in another assessment
        serializer = serializers.GroupResultSerializer(
            data=self._payload(epi_data.result, other.group)
        )
        assert not serializer.is_valid()
        assert "different assessments" in str(serializer.errors["non_field_errors"])

        # result in another assessment
        serializer = serializers.GroupResultSerializer(
            data=self._payload(other.result, epi_data.group_1)
        )
        assert not serializer.is_valid()
        assert "different assessments" in str(serializer.errors["non_field_errors"])

    def test_update(self, epi_data, new_group):
        instance = epi_data.group_results[0]
        serializer = serializers.GroupResultSerializer(
            instance,
            data={"n": 11, "group": new_group.id, "result": epi_data.result.id},
            partial=True,
        )
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.n == 11
        assert instance.group == new_group

    def test_update_other_fields_only(self, epi_data):
        serializer = serializers.GroupResultSerializer(
            epi_data.group_results[0], data={"n": 12}, partial=True
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().n == 12

    def test_update_different_assessment(self, epi_data, other):
        instance = epi_data.group_results[0]
        serializer = serializers.GroupResultSerializer(
            instance, data={"group": other.group.id}, partial=True
        )
        assert not serializer.is_valid()
        assert "Supplied group is not in the assessment." in str(serializer.errors)

        serializer = serializers.GroupResultSerializer(
            instance, data={"result": other.result.id}, partial=True
        )
        assert not serializer.is_valid()
        assert "Supplied result is not in the assessment." in str(serializer.errors)


@pytest.mark.django_db
class TestResultSerializer:
    def _payload(self, epi_data, **kw):
        data = {
            "outcome": epi_data.outcome.id,
            "comparison_set": epi_data.comparison_set.id,
            "name": "Result 2",
            "metric": "Odds Ratio (test)",
            "dose_response": "non-monotonic",
            "statistical_power": "underpowered (sample size is 50 to <75% required)",
            "estimate_type": "median",
            "variance_type": "SEM",
            "resulttags": ["Tag 1"],
        }
        data.update(kw)
        return data

    def test_read(self, epi_data):
        data = serializers.ResultSerializer(epi_data.result).data
        assert data["dose_response"] == "monotonic"
        assert data["statistical_power"] == "not reported or calculated"
        assert data["estimate_type"] == "mean"
        assert data["variance_type"] == "SD"
        assert data["metric"]["abbreviation"] == "OR"
        assert data["url"] == epi_data.result.get_absolute_url()
        assert data["factors"] == [
            {
                "id": epi_data.adjustment_factor.id,
                "description": "Age",
                "included_in_final_model": True,
            }
        ]
        assert data["resulttags"] == [{"name": "Tag 1", "slug": "tag-1"}]
        assert data["comparison_set"]["exposure"]["name"] == "Exposure 1"

    def test_read_calculated_group_results(self, epi_data):
        rgs = serializers.ResultSerializer(epi_data.result).data["results"]
        assert [rg["group"]["name"] for rg in rgs] == ["Low", "High"]
        assert [rg["stdev"] for rg in rgs] == [0.1, 0.1]
        assert [rg["percentControlMean"] for rg in rgs] == [0.0, 100.0]
        assert rgs[1]["percentControlLow"] < 100.0 < rgs[1]["percentControlHigh"]
        # confidence intervals were reported, so they're not calculated
        assert [rg["lower_ci"] for rg in rgs] == [0.5, 1.5]
        assert "ci_calc" not in rgs[0]

    def test_read_calculates_confidence_intervals(self, epi_data):
        for rg in epi_data.group_results:
            rg.lower_ci = rg.upper_ci = None
            rg.save()
        rgs = serializers.ResultSerializer(epi_data.result).data["results"]
        assert all(rg["ci_calc"] for rg in rgs)
        assert rgs[0]["lower_ci"] < rgs[0]["estimate"] < rgs[0]["upper_ci"]

    def test_create(self, epi_data):
        serializer = serializers.ResultSerializer(data=self._payload(epi_data))
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.metric == epi_data.metric
        assert instance.dose_response == constants.DoseResponse.NM
        assert instance.estimate_type == constants.EstimateType.MEDIAN
        assert list(instance.resulttags.all()) == [epi_data.effect_tag]

    def test_create_without_tags(self, epi_data):
        payload = self._payload(epi_data)
        payload.pop("resulttags")
        serializer = serializers.ResultSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().resulttags.count() == 0

    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"resulttags": ["Nope"]}, "resulttags"),
            ({"resulttags": [1]}, "resulttags"),
            ({"metric": "Nope"}, "metric"),
            ({"dose_response": "bad"}, "dose_response"),
            ({"comparison_set": -1}, "comparison_set"),
        ],
    )
    def test_invalid(self, epi_data, overrides, field):
        serializer = serializers.ResultSerializer(data=self._payload(epi_data, **overrides))
        assert not serializer.is_valid()
        assert field in serializer.errors

    def test_update_tags(self, epi_data):
        payload = {"resulttags": []}
        serializer = serializers.ResultSerializer(
            epi_data.result, data=payload, partial=True, context={"request": _request(payload)}
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().resulttags.count() == 0

        payload = {"resulttags": ["Tag 1"]}
        serializer = serializers.ResultSerializer(
            epi_data.result, data=payload, partial=True, context={"request": _request(payload)}
        )
        assert serializer.is_valid(), serializer.errors
        assert list(serializer.save().resulttags.all()) == [epi_data.effect_tag]

    def test_update_without_tags_keeps_existing(self, epi_data):
        payload = {"name": "Renamed"}
        serializer = serializers.ResultSerializer(
            epi_data.result, data=payload, partial=True, context={"request": _request(payload)}
        )
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.name == "Renamed"
        assert list(instance.resulttags.all()) == [epi_data.effect_tag]


@pytest.mark.django_db
class TestOutcomeSerializer:
    def _payload(self, epi_data, **kw):
        data = {
            "assessment": epi_data.assessment.id,
            "study_population": epi_data.study_population.id,
            "name": "Outcome 2",
            "diagnostic": "registry",
            "diagnostic_description": "from registry",
            "effects": ["Tag 1"],
        }
        data.update(kw)
        return data

    def test_read(self, epi_data):
        epi_data.outcome.effects.add(epi_data.effect_tag)
        data = serializers.OutcomeSerializer(epi_data.outcome).data
        assert data["diagnostic"] == "medical records"
        assert data["can_create_sets"] is False
        assert data["effects"] == [{"name": "Tag 1", "slug": "tag-1"}]
        assert data["study_population"]["id"] == epi_data.study_population.id
        assert [r["id"] for r in data["results"]] == [epi_data.result.id]
        assert data["comparison_sets"] == []
        assert data["url"] == epi_data.outcome.get_absolute_url()

    def test_create(self, epi_data):
        serializer = serializers.OutcomeSerializer(data=self._payload(epi_data))
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.diagnostic == constants.Diagnostic.RE
        assert list(instance.effects.all()) == [epi_data.effect_tag]

    def test_create_without_effects(self, epi_data):
        payload = self._payload(epi_data)
        payload.pop("effects")
        serializer = serializers.OutcomeSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().effects.count() == 0

    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"effects": ["Nope"]}, "effects"),
            ({"diagnostic": "bad"}, "diagnostic"),
            ({"study_population": -1}, "study_population"),
        ],
    )
    def test_invalid(self, epi_data, overrides, field):
        serializer = serializers.OutcomeSerializer(data=self._payload(epi_data, **overrides))
        assert not serializer.is_valid()
        assert field in serializer.errors

    def test_update_effects(self, epi_data):
        payload = {"effects": ["Tag 1"]}
        serializer = serializers.OutcomeSerializer(
            epi_data.outcome, data=payload, partial=True, context={"request": _request(payload)}
        )
        assert serializer.is_valid(), serializer.errors
        assert list(serializer.save().effects.all()) == [epi_data.effect_tag]

        payload = {"effects": []}
        serializer = serializers.OutcomeSerializer(
            epi_data.outcome, data=payload, partial=True, context={"request": _request(payload)}
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().effects.count() == 0

    def test_update_without_effects_keeps_existing(self, epi_data):
        epi_data.outcome.effects.add(epi_data.effect_tag)
        payload = {"name": "Renamed"}
        serializer = serializers.OutcomeSerializer(
            epi_data.outcome, data=payload, partial=True, context={"request": _request(payload)}
        )
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.name == "Renamed"
        assert list(instance.effects.all()) == [epi_data.effect_tag]


@pytest.mark.django_db
class TestComparisonSetSerializer:
    @pytest.fixture
    def second_study(self, epi_data):
        """An outcome, population and exposure in another study of the same assessment."""
        study = baker.make("study.Study", assessment=epi_data.assessment, epi=True)
        population = baker.make("epi.StudyPopulation", study=study, design=constants.Design.CC)
        return SimpleNamespace(
            population=population,
            exposure=baker.make("epi.Exposure", study_population=population),
            outcome=baker.make(
                "epi.Outcome", assessment=epi_data.assessment, study_population=population
            ),
        )

    def test_read(self, epi_data):
        data = serializers.ComparisonSetSerializer(epi_data.comparison_set).data
        assert data["name"] == "Comparison set 1"
        assert data["url"] == epi_data.comparison_set.get_absolute_url()
        assert data["exposure"]["id"] == epi_data.exposure.id
        assert data["study_population"]["id"] == epi_data.study_population.id
        assert data["outcome"] is None
        assert [g["name"] for g in data["groups"]] == ["Low", "High"]

    def test_read_outcome_level(self, epi_data):
        cs = baker.make(
            "epi.ComparisonSet", outcome=epi_data.outcome, study_population=None, exposure=None
        )
        data = serializers.ComparisonSetSerializer(cs).data
        assert data["outcome"]["id"] == epi_data.outcome.id
        assert data["study_population"] is None
        assert data["exposure"] is None

    def test_create_study_population_level(self, epi_data):
        payload = {
            "name": "New set",
            "study_population": epi_data.study_population.id,
            "exposure": epi_data.exposure.id,
        }
        serializer = serializers.ComparisonSetSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.study_population == epi_data.study_population
        assert instance.exposure == epi_data.exposure

    def test_create_outcome_level(self, epi_data):
        payload = {
            "name": "New set",
            "outcome": epi_data.outcome.id,
            "exposure": epi_data.exposure.id,
        }
        serializer = serializers.ComparisonSetSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.outcome == epi_data.outcome
        assert instance.study_population is None

    def test_create_without_exposure(self, epi_data):
        payload = {"name": "New set", "outcome": epi_data.outcome.id}
        serializer = serializers.ComparisonSetSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().exposure is None

    def test_create_requires_exactly_one_parent(self, epi_data):
        for payload in (
            {"name": "New set"},
            {
                "name": "New set",
                "outcome": epi_data.outcome.id,
                "study_population": epi_data.study_population.id,
            },
        ):
            serializer = serializers.ComparisonSetSerializer(data=payload)
            assert not serializer.is_valid()
            assert "but not both" in str(serializer.errors["non_field_errors"])

    def test_create_exposure_other_study(self, epi_data, second_study):
        payload = {
            "name": "New set",
            "study_population": epi_data.study_population.id,
            "exposure": second_study.exposure.id,
        }
        serializer = serializers.ComparisonSetSerializer(data=payload)
        assert not serializer.is_valid()
        assert "exposure and study_population are part of different studies" in str(
            serializer.errors
        )

        payload = {
            "name": "New set",
            "outcome": epi_data.outcome.id,
            "exposure": second_study.exposure.id,
        }
        serializer = serializers.ComparisonSetSerializer(data=payload)
        assert not serializer.is_valid()
        assert "exposure and outcome are part of different studies" in str(serializer.errors)

    def test_update(self, epi_data):
        serializer = serializers.ComparisonSetSerializer(
            epi_data.comparison_set,
            data={"name": "Renamed", "exposure": epi_data.exposure.id},
            partial=True,
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().name == "Renamed"

    def test_update_both_parents(self, epi_data):
        # an existing study population set can't also be given an outcome
        serializer = serializers.ComparisonSetSerializer(
            epi_data.comparison_set, data={"outcome": epi_data.outcome.id}, partial=True
        )
        assert not serializer.is_valid()
        assert "but not both" in str(serializer.errors)

    def test_update_other_study(self, epi_data, second_study):
        cs = epi_data.comparison_set
        for field, value, message in [
            ("exposure", second_study.exposure.id, "Supplied exposure not in study."),
            (
                "study_population",
                second_study.population.id,
                "Supplied study_population not study.",
            ),
        ]:
            serializer = serializers.ComparisonSetSerializer(cs, data={field: value}, partial=True)
            assert not serializer.is_valid()
            assert message in str(serializer.errors), field

        outcome_cs = baker.make(
            "epi.ComparisonSet", outcome=epi_data.outcome, study_population=None, exposure=None
        )
        serializer = serializers.ComparisonSetSerializer(
            outcome_cs, data={"outcome": second_study.outcome.id}, partial=True
        )
        assert not serializer.is_valid()
        assert "Supplied outcome not in study." in str(serializer.errors)

        serializer = serializers.ComparisonSetSerializer(
            outcome_cs, data={"outcome": epi_data.outcome.id}, partial=True
        )
        assert serializer.is_valid(), serializer.errors


@pytest.mark.django_db
class TestCleanupSerializers:
    def test_outcome(self, epi_data):
        data = serializers.OutcomeCleanupFieldsSerializer(epi_data.outcome).data
        assert dict(data) == {
            "study_short_citation": "Foo et al. 2020",
            "name": "Outcome 1",
            "system": "Cardiovascular",
            "effect": "Blood pressure",
            "effect_subtype": "Systolic",
            "id": epi_data.outcome.id,
        }

    def test_study_population(self, epi_data):
        data = serializers.StudyPopulationCleanupFieldsSerializer(epi_data.study_population).data
        assert dict(data) == {
            "study_short_citation": "Foo et al. 2020",
            "name": "Population 1",
            "age_profile": "Adults",
            "source": "Registry",
            "region": "Midwest",
            "comments": "",
            "id": epi_data.study_population.id,
        }

    def test_exposure(self, epi_data):
        data = serializers.ExposureCleanupFieldsSerializer(epi_data.exposure).data
        assert dict(data) == {
            "study_short_citation": "Foo et al. 2020",
            "metric_description": "",
            "analytical_method": "LC-MS",
            "id": epi_data.exposure.id,
        }

    def test_dynamic_fields(self, epi_data):
        request = _request(query="?fields=system")
        serializer = serializers.OutcomeCleanupFieldsSerializer(
            epi_data.outcome, context={"request": request}
        )
        assert set(serializer.data) == {"id", "name", "system"}
