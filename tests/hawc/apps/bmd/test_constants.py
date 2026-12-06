import json

import pybmds
import pytest
from pybmds.constants import Dtype
from pydantic import ValidationError

from hawc.apps.animal.constants import DataType
from hawc.apps.bmd import constants


def test_bmds2_defaults():
    defaults = constants.bmds2_defaults()
    assert {"logic", "model_options", "bmr_options"} <= set(defaults)
    # cached
    assert constants.bmds2_defaults() is defaults


class TestChoices:
    def test_dichotomous_bmr(self):
        assert constants.DichtomoumsBmrChoices.Extra.label == "Extra Risk"
        assert constants.DichtomoumsBmrChoices.Added.label == "Added Risk"

    def test_continuous_bmr(self):
        labels = [label for _, label in constants.ContinuousBmrChoices.choices]
        assert labels == ["Standard Deviation", "Relative Deviation", "Absolute Deviation"]

    def test_dist_type(self):
        labels = [label for _, label in constants.ContinuousDistTypeChoices.choices]
        assert labels == ["Constant", "Non-constant"]


class TestInputSettings:
    def test_dichotomous_defaults(self):
        settings = constants.DichotomousInputSettings(dose_units_id=1)
        assert settings.num_doses_dropped == 0
        assert settings.bmr_type == pybmds.DichotomousRiskType.ExtraRisk
        assert settings.bmr_value == 0.1

    def test_continuous_defaults(self):
        settings = constants.ContinuousInputSettings(dose_units_id=1)
        assert settings.bmr_type == pybmds.ContinuousRiskType.StandardDeviation
        assert settings.bmr_value == 1
        assert settings.variance_model == pybmds.ContinuousDistType.normal

    @pytest.mark.parametrize(
        "cls", [constants.DichotomousInputSettings, constants.ContinuousInputSettings]
    )
    @pytest.mark.parametrize(
        "kwargs", [{"num_doses_dropped": -1}, {"bmr_value": 0}, {"bmr_value": -1}, {}]
    )
    def test_invalid(self, cls, kwargs):
        data = {"dose_units_id": 1, **kwargs}
        if kwargs == {}:
            data.pop("dose_units_id")
        with pytest.raises(ValidationError):
            cls(**data)

    def test_add_models_dichotomous(self):
        session = pybmds.Session(
            dataset=pybmds.DichotomousDataset(
                doses=[0, 1, 10], ns=[10, 10, 10], incidences=[0, 1, 5]
            )
        )
        constants.DichotomousInputSettings(dose_units_id=1, bmr_value=0.2).add_models(session)
        assert len(session.models) == 11
        assert {m.settings.bmr for m in session.models} == {0.2}

    def test_add_models_continuous(self):
        session = pybmds.Session(
            dataset=pybmds.ContinuousDataset(
                doses=[0, 1, 10], ns=[10, 10, 10], means=[1, 2, 3], stdevs=[1, 1, 1]
            )
        )
        settings = constants.ContinuousInputSettings(
            dose_units_id=1,
            bmr_value=2,
            variance_model=pybmds.ContinuousDistType.normal_ncv,
        )
        settings.add_models(session)
        assert len(session.models) == 7
        assert {m.settings.bmr for m in session.models} == {2}
        assert {m.settings.disttype for m in session.models} == {
            pybmds.ContinuousDistType.normal_ncv
        }


class TestBmdInputSettings:
    def test_union_selection(self):
        data = {
            "dtype": "D",
            "settings": {"dose_units_id": 1, "bmr_type": 1, "bmr_value": 0.1},
        }
        assert isinstance(
            constants.BmdInputSettings.model_validate(data).settings,
            constants.DichotomousInputSettings,
        )

    def test_add_models(self):
        session = pybmds.Session(
            dataset=pybmds.DichotomousDataset(
                doses=[0, 1, 10], ns=[10, 10, 10], incidences=[0, 1, 5]
            )
        )
        settings = constants.BmdInputSettings(
            dtype=Dtype.DICHOTOMOUS,
            settings=constants.DichotomousInputSettings(dose_units_id=1),
        )
        settings.add_models(session)
        assert len(session.models) == 11

    def test_version(self):
        with pytest.raises(ValidationError):
            constants.BmdInputSettings(
                version=1,
                dtype=Dtype.CONTINUOUS,
                settings=constants.ContinuousInputSettings(dose_units_id=1),
            )

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("attr", "dtype", "settings_cls"),
        [
            ("continuous", Dtype.CONTINUOUS, constants.ContinuousInputSettings),
            ("dichotomous", Dtype.DICHOTOMOUS, constants.DichotomousInputSettings),
            ("dichotomous_cancer", Dtype.DICHOTOMOUS, constants.DichotomousInputSettings),
        ],
    )
    def test_create_default(self, bmd_data, attr, dtype, settings_cls):
        endpoint = getattr(bmd_data, attr)
        inputs = constants.BmdInputSettings.create_default(endpoint)
        assert inputs.dtype == dtype
        assert isinstance(inputs.settings, settings_cls)
        # first dose units are used
        assert inputs.settings.dose_units_id == endpoint.get_doses_json(False)[0]["id"]

    @pytest.mark.django_db
    def test_create_default_unsupported(self, bmd_data):
        with pytest.raises(ValueError, match="Cannot create default"):
            constants.BmdInputSettings.create_default(bmd_data.not_reported)

    def test_roundtrip(self):
        inputs = constants.BmdInputSettings(
            dtype=Dtype.CONTINUOUS,
            settings=constants.ContinuousInputSettings(dose_units_id=3, bmr_value=2),
        )
        data = json.loads(inputs.model_dump_json())
        assert constants.BmdInputSettings.model_validate(data) == inputs


class TestGetInputOptions:
    def test_continuous(self):
        options = constants.get_input_options(DataType.CONTINUOUS)
        assert options["dtype"] == DataType.CONTINUOUS
        assert [t["label"] for t in options["bmr_types"]] == [
            "Standard Deviation",
            "Relative Deviation",
            "Absolute Deviation",
        ]
        assert [t["label"] for t in options["dist_types"]] == ["Constant", "Non-constant"]

    @pytest.mark.parametrize("dtype", [DataType.DICHOTOMOUS, DataType.DICHOTOMOUS_CANCER])
    def test_dichotomous(self, dtype):
        options = constants.get_input_options(dtype)
        assert options["dtype"] == DataType.DICHOTOMOUS
        assert [t["label"] for t in options["bmr_types"]] == ["Extra Risk", "Added Risk"]
        assert "dist_types" not in options

    @pytest.mark.parametrize("dtype", [DataType.NR, DataType.PERCENT_DIFFERENCE, "unknown"])
    def test_unknown(self, dtype):
        with pytest.raises(ValueError, match="Unknown data type"):
            constants.get_input_options(dtype)


class TestSelectedModel:
    def test_defaults(self):
        selected = constants.SelectedModel()
        assert selected.version == 2
        assert selected.bmds_model_index == -1
        assert selected.model_dump(by_alias=True) == {
            "version": 2,
            "model_index": -1,
            "bmdl": None,
            "bmd": None,
            "bmdu": None,
            "model": "",
            "bmr": "",
            "notes": "",
        }

    def test_alias_validation(self):
        selected = constants.SelectedModel.model_validate({"model_index": 3, "notes": "hi"})
        assert selected.bmds_model_index == 3

    def test_to_bmd_output(self):
        assert constants.SelectedModel().to_bmd_output() == {"model_index": None, "notes": ""}
        selected = constants.SelectedModel(model_index=2, notes="notes!")
        assert selected.to_bmd_output() == {"model_index": 2, "notes": "notes!"}
