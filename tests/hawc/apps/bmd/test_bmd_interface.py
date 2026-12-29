import pybmds
import pytest

from hawc.apps.bmd import bmd_interface, constants


def test_version():
    assert bmd_interface.version() == pybmds.__version__


@pytest.mark.django_db
class TestBuildDataset:
    @pytest.mark.parametrize("n_drop", [0, 1, 2])
    def test_dichotomous(self, bmd_data, n_drop):
        dataset = bmd_interface.build_dataset(
            bmd_data.dichotomous, bmd_data.dose_units.id, n_drop_doses=n_drop
        )
        assert isinstance(dataset, pybmds.DichotomousDataset)
        assert dataset.num_dose_groups == 5 - n_drop

    def test_dichotomous_cancer(self, bmd_data):
        endpoint = bmd_data.dichotomous
        endpoint.data_type = "DC"
        dataset = bmd_interface.build_dataset(endpoint, bmd_data.dose_units.id)
        assert isinstance(dataset, pybmds.DichotomousDataset)

    def test_continuous(self, bmd_data):
        dataset = bmd_interface.build_dataset(bmd_data.continuous, bmd_data.dose_units.id)
        assert isinstance(dataset, pybmds.ContinuousDataset)
        assert dataset.num_dose_groups == 5

    def test_unsupported_data_type(self, bmd_data):
        with pytest.raises(ValueError, match="Cannot create BMDS dataset"):
            bmd_interface.build_dataset(bmd_data.percent_diff, bmd_data.dose_units.id)


@pytest.mark.django_db
class TestExecuteAndReport:
    def test_build_and_execute(self, bmd_data):
        inputs = constants.BmdInputSettings.create_default(bmd_data.dichotomous)
        session = bmd_interface.build_and_execute(bmd_data.dichotomous, inputs)
        assert len(session.models) == 11

    def test_create_report(self, bmd_executed):
        session = bmd_executed.get_session()
        versions = bmd_executed.outputs["version"]
        export = bmd_interface.create_report(session, "My Name", "https://example.com/x/", versions)
        assert export.filename == "my-name"
        text = "\n".join(p.text for p in export.docx.paragraphs)
        assert "My Name" in text
        assert "BMDS Version:" in text
