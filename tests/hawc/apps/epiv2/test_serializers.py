import pytest
from model_bakery import baker
from rest_framework import serializers as drf_serializers

from hawc.apps.epiv2 import constants, models, serializers


def design_payload(study, **kw) -> dict:
    data = {
        "study_id": study.id,
        "summary": "A population",
        "study_design": "CC",
        "source": "GP",
        "age_profile": ["AD"],
        "sex": "B",
        "participant_n": 10,
        "countries": ["US"],
    }
    data.update(kw)
    return data


@pytest.mark.django_db
class TestDesignSerializer:
    def test_read(self, epiv2_data):
        data = serializers.DesignSerializer(epiv2_data.design).data
        assert data["study_design"] == "Cohort"
        assert data["source"] == "General population"
        assert data["sex"] == "Male and Female"
        assert data["age_profile"] == ["Adults", "Children and adolescents <18 yrs"]
        assert data["countries"] == [{"code": "US", "name": "United States"}]
        assert data["url"] == epiv2_data.design.get_absolute_url()
        assert data["study"]["id"] == epiv2_data.study.id
        assert [c["name"] for c in data["chemicals"]] == ["BPA"]
        assert data["chemicals"][0]["dsstox"]["dtxsid"] == "DTXSID7020182"
        assert [e["name"] for e in data["exposures"]] == ["Exposure 1"]
        assert [e["name"] for e in data["exposure_levels"]] == ["Level 1"]
        assert [o["endpoint"] for o in data["outcomes"]] == ["Systolic"]
        assert [a["name"] for a in data["adjustment_factors"]] == ["Set A"]
        assert len(data["data_extractions"]) == 1
        assert "created" not in data
        assert "last_updated" not in data

    def test_create(self, epiv2_data):
        serializer = serializers.DesignSerializer(data=design_payload(epiv2_data.study))
        assert serializer.is_valid(), serializer.errors
        design = serializer.save()
        assert design.study == epiv2_data.study
        assert design.age_profile == ["AD"]
        assert design.study_design == "CC"
        assert [c.code for c in design.countries.all()] == ["US"]

    def test_create_choice_labels(self, epiv2_data):
        data = design_payload(
            epiv2_data.study,
            study_design="case-control",
            source="general population",
            sex="Male",
            age_profile=["adults", "PW"],
        )
        serializer = serializers.DesignSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        design = serializer.save()
        assert design.study_design == "CC"
        assert design.source == "GP"
        assert design.sex == "M"
        assert design.age_profile == ["AD", "PW"]

    def test_create_without_countries(self, epiv2_data):
        data = design_payload(epiv2_data.study)
        data["countries"] = []
        serializer = serializers.DesignSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().countries.count() == 0

    def test_create_defaults_age_profile(self, epiv2_data):
        validated = design_payload(epiv2_data.study)
        validated.pop("age_profile")
        validated.update(study=epiv2_data.study, countries=[])
        validated.pop("study_id")
        design = serializers.DesignSerializer().create(validated)
        assert design.age_profile == []

    def test_update(self, epiv2_data):
        data = design_payload(epiv2_data.study, summary="updated")
        serializer = serializers.DesignSerializer(epiv2_data.design, data=data)
        assert serializer.is_valid(), serializer.errors
        design = serializer.save()
        assert design.summary == "updated"
        assert design.age_profile == ["AD"]
        assert [c.code for c in design.countries.all()] == ["US"]

    def test_partial_update_keeps_countries(self, epiv2_data):
        serializer = serializers.DesignSerializer(
            epiv2_data.design, data={"summary": "changed"}, partial=True
        )
        assert serializer.is_valid(), serializer.errors
        design = serializer.save()
        assert design.summary == "changed"
        assert [c.code for c in design.countries.all()] == ["US"]

    def test_update_replaces_countries(self, epiv2_data):
        baker.make("epi.Country", code="CA", name="Canada")
        data = design_payload(epiv2_data.study, countries=["CA"])
        serializer = serializers.DesignSerializer(epiv2_data.design, data=data)
        assert serializer.is_valid(), serializer.errors
        assert [c.code for c in serializer.save().countries.all()] == ["CA"]

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("study_design", "invalid"),
            ("source", "invalid"),
            ("sex", "invalid"),
            ("age_profile", ["invalid"]),
            ("countries", ["ZZ"]),
            ("participant_n", -1),
        ],
    )
    def test_invalid(self, epiv2_data, field, value):
        serializer = serializers.DesignSerializer(
            data=design_payload(epiv2_data.study, **{field: value})
        )
        assert not serializer.is_valid()
        assert field in serializer.errors

    def test_study_required(self, epiv2_data):
        data = design_payload(epiv2_data.study)
        data.pop("study_id")
        serializer = serializers.DesignSerializer(data=data)
        assert not serializer.is_valid()
        assert "study_id" in serializer.errors

    def test_id_lookup(self, epiv2_data):
        # a design may be referenced by its id
        design = serializers.DesignSerializer().to_internal_value(epiv2_data.design.id)
        assert design == epiv2_data.design
        with pytest.raises(drf_serializers.ValidationError):
            serializers.DesignSerializer().to_internal_value(-1)


@pytest.mark.django_db
class TestChemicalSerializer:
    def test_read(self, epiv2_data):
        data = serializers.ChemicalSerializer(epiv2_data.chemical).data
        assert data["name"] == "BPA"
        assert data["dsstox"]["dtxsid"] == "DTXSID7020182"
        assert "dsstox_id" not in data

    def test_write_dsstox(self, epiv2_data):
        data = {"design": epiv2_data.design.id, "name": "PFOA", "dsstox_id": "DTXSID7020182"}
        serializer = serializers.ChemicalSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().dsstox == epiv2_data.dsstox

    def test_dsstox_optional(self, epiv2_data):
        data = {"design": epiv2_data.design.id, "name": "PFOA", "dsstox_id": None}
        serializer = serializers.ChemicalSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().dsstox is None


@pytest.mark.django_db
class TestExposureSerializer:
    def test_read(self, epiv2_data):
        data = serializers.ExposureSerializer(epiv2_data.exposure).data
        assert data["exposure_route"] == "Oral"
        assert data["biomonitoring_matrix"] == "Urine"
        assert data["biomonitoring_source"] == "From participant"
        assert "created" not in data

    def test_write(self, epiv2_data):
        data = {
            "design": epiv2_data.design.id,
            "name": "new",
            "measurement_type": ["Air"],
            "exposure_route": "inhalation",
            "biomonitoring_matrix": "",
            "biomonitoring_source": "",
        }
        serializer = serializers.ExposureSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        exposure = serializer.save()
        assert exposure.exposure_route == "IH"
        assert exposure.biomonitoring_matrix == ""
        assert exposure.biomonitoring_source == ""

    def test_read_blank(self, epiv2_data):
        epiv2_data.exposure.biomonitoring_matrix = ""
        data = serializers.ExposureSerializer(epiv2_data.exposure).data
        assert data["biomonitoring_matrix"] == ""


@pytest.mark.django_db
class TestOutcomeAndFactorSerializers:
    def test_outcome(self, epiv2_data):
        assert serializers.OutcomeSerializer(epiv2_data.outcome).data["system"] == "Cardiovascular"
        data = {
            "design": epiv2_data.design.id,
            "system": "hepatic",
            "effect": "e",
            "endpoint": "x",
        }
        serializer = serializers.OutcomeSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().system == constants.HealthOutcomeSystem.HP

    def test_adjustment_factor(self, epiv2_data):
        data = {"design": epiv2_data.design.id, "name": "B", "description": "age"}
        serializer = serializers.AdjustmentFactorSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().name == "B"


@pytest.mark.django_db
class TestSameDesignMixin:
    @pytest.fixture
    def other(self, epiv2_data):
        """Objects in a different design within the same study."""
        design = baker.make("epiv2.Design", study=epiv2_data.study, age_profile=[])
        chemical = baker.make("epiv2.Chemical", design=design)
        exposure = baker.make("epiv2.Exposure", design=design)
        outcome = baker.make("epiv2.Outcome", design=design)
        factors = baker.make("epiv2.AdjustmentFactor", design=design)
        level = baker.make(
            "epiv2.ExposureLevel", design=design, chemical=chemical, exposure_measurement=exposure
        )
        return type(
            "Other",
            (),
            dict(
                design=design,
                chemical=chemical,
                exposure=exposure,
                outcome=outcome,
                factors=factors,
                level=level,
            ),
        )

    def level_payload(self, epiv2_data, **kw) -> dict:
        data = {
            "design": epiv2_data.design.id,
            "name": "new level",
            "chemical_id": epiv2_data.chemical.id,
            "exposure_measurement_id": epiv2_data.exposure.id,
            "variance_type": "SD",
            "ci_type": "NA",
        }
        data.update(kw)
        return data

    def extraction_payload(self, epiv2_data, **kw) -> dict:
        data = {
            "design": epiv2_data.design.id,
            "outcome_id": epiv2_data.outcome.id,
            "exposure_level_id": epiv2_data.exposure_level.id,
            "factors_id": epiv2_data.factors.id,
            "effect_estimate": 1.5,
            "ci_type": "P95",
            "variance_type": 0,
            "significant": "Yes",
            "adverse_direction": "unspecified",
        }
        data.update(kw)
        return data

    def test_exposure_level_valid(self, epiv2_data):
        serializer = serializers.ExposureLevelSerializer(data=self.level_payload(epiv2_data))
        assert serializer.is_valid(), serializer.errors
        level = serializer.save()
        assert level.chemical == epiv2_data.chemical
        assert level.variance_type == constants.VarianceType.SD

    def test_exposure_level_read(self, epiv2_data):
        data = serializers.ExposureLevelSerializer(epiv2_data.exposure_level).data
        assert data["chemical"]["name"] == "BPA"
        assert data["exposure_measurement"]["name"] == "Exposure 1"
        assert data["variance_type"] == "SD"
        assert data["ci_type"] == "5th/95th percentile"
        assert "chemical_id" not in data

    def test_exposure_level_wrong_chemical(self, epiv2_data, other):
        data = self.level_payload(epiv2_data, chemical_id=other.chemical.id)
        serializer = serializers.ExposureLevelSerializer(data=data)
        assert not serializer.is_valid()
        assert list(serializer.errors) == ["chemical_id"]
        assert "does not belong to the correct design" in str(serializer.errors["chemical_id"])

    def test_exposure_level_wrong_exposure_and_chemical(self, epiv2_data, other):
        data = self.level_payload(
            epiv2_data, chemical_id=other.chemical.id, exposure_measurement_id=other.exposure.id
        )
        serializer = serializers.ExposureLevelSerializer(data=data)
        assert not serializer.is_valid()
        assert set(serializer.errors) == {"chemical_id", "exposure_measurement_id"}

    def test_exposure_level_update_uses_instance_design(self, epiv2_data, other):
        # design is not in the payload, so it is taken from the instance
        serializer = serializers.ExposureLevelSerializer(
            epiv2_data.exposure_level, data={"chemical_id": other.chemical.id}, partial=True
        )
        assert not serializer.is_valid()
        assert "chemical_id" in serializer.errors

        ok = serializers.ExposureLevelSerializer(
            epiv2_data.exposure_level, data={"chemical_id": epiv2_data.chemical.id}, partial=True
        )
        assert ok.is_valid(), ok.errors

    def test_update_without_related_fields_skips_validation(self, epiv2_data):
        serializer = serializers.ExposureLevelSerializer(
            epiv2_data.exposure_level, data={"name": "renamed"}, partial=True
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().name == "renamed"

    def test_contextual_design_missing(self, epiv2_data):
        serializer = serializers.ExposureLevelSerializer(data={"design": -1})
        with pytest.raises(drf_serializers.ValidationError) as exc:
            serializer._get_contextual_design()
        assert "could not determine contextual design" in str(exc.value)

        serializer = serializers.ExposureLevelSerializer(data={})
        with pytest.raises(drf_serializers.ValidationError):
            serializer._get_contextual_design()

    def test_data_extraction_valid(self, epiv2_data):
        serializer = serializers.DataExtractionSerializer(data=self.extraction_payload(epiv2_data))
        assert serializer.is_valid(), serializer.errors
        extraction = serializer.save()
        assert extraction.significant == constants.Significant.YES
        assert extraction.factors == epiv2_data.factors

    def test_data_extraction_read(self, epiv2_data):
        data = serializers.DataExtractionSerializer(epiv2_data.data_extraction).data
        assert data["outcome"]["endpoint"] == "Systolic"
        assert data["exposure_level"]["name"] == "Level 1"
        assert data["factors"]["name"] == "Set A"
        assert data["significant"] == "Yes"
        assert data["adverse_direction"] == "↑"

    def test_data_extraction_factors_optional(self, epiv2_data):
        data = self.extraction_payload(epiv2_data, factors_id=None)
        serializer = serializers.DataExtractionSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        assert serializer.save().factors is None

    def test_data_extraction_wrong_design(self, epiv2_data, other):
        data = self.extraction_payload(
            epiv2_data,
            outcome_id=other.outcome.id,
            exposure_level_id=other.level.id,
            factors_id=other.factors.id,
        )
        serializer = serializers.DataExtractionSerializer(data=data)
        assert not serializer.is_valid()
        assert set(serializer.errors) == {"outcome_id", "exposure_level_id", "factors_id"}


@pytest.mark.django_db
class TestCleanupSerializers:
    @pytest.mark.parametrize(
        ("serializer", "attr", "model"),
        [
            (serializers.DesignCleanupSerializer, "design", models.Design),
            (serializers.ChemicalCleanupSerializer, "chemical", models.Chemical),
            (serializers.ExposureCleanupSerializer, "exposure", models.Exposure),
            (serializers.ExposureLevelCleanupSerializer, "exposure_level", models.ExposureLevel),
            (serializers.OutcomeCleanupSerializer, "outcome", models.Outcome),
            (serializers.AdjustmentFactorCleanupSerializer, "factors", models.AdjustmentFactor),
            (
                serializers.DataExtractionCleanupSerializer,
                "data_extraction",
                models.DataExtraction,
            ),
        ],
    )
    def test_fields(self, epiv2_data, serializer, attr, model):
        data = serializer(getattr(epiv2_data, attr)).data
        assert data["id"] == getattr(epiv2_data, attr).id
        assert data["study_short_citation"] == "Foo et al. 2020"
        assert set(data) == {"id", "study_short_citation", *model.TEXT_CLEANUP_FIELDS}
