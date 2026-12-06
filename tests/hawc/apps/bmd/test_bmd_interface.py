import pybmds
import pytest

from hawc.apps.bmd import bmd_interface, constants


def test_version():
    assert bmd_interface.version() == pybmds.__version__


@pytest.mark.django_db
class TestBuildDataset:
    def test_continuous(self, bmd_data):
        dataset = bmd_interface.build_dataset(bmd_data.continuous, bmd_data.dose_units.id)
        assert isinstance(dataset, pybmds.ContinuousDataset)
        assert dataset.doses == [0, 1, 10, 100, 1000]
        assert dataset.ns == [10] * 5
        assert dataset.means == [10, 11, 14, 20, 30]
        assert dataset.stdevs == [2, 2, 2.5, 3, 4]

    @pytest.mark.parametrize("attr", ["dichotomous", "dichotomous_cancer"])
    def test_dichotomous(self, bmd_data, attr):
        dataset = bmd_interface.build_dataset(getattr(bmd_data, attr), bmd_data.dose_units.id)
        assert isinstance(dataset, pybmds.DichotomousDataset)
        assert dataset.doses == [0, 1, 10, 100, 1000]
        assert dataset.incidences == [0, 1, 3, 6, 9]

    @pytest.mark.parametrize(("n_drop", "expected"), [(0, 5), (1, 4), (2, 3)])
    def test_drop_doses(self, bmd_data, n_drop, expected):
        dataset = bmd_interface.build_dataset(
            bmd_data.continuous, bmd_data.dose_units.id, n_drop_doses=n_drop
        )
        assert dataset.num_dose_groups == expected
        # doses are dropped from the top
        assert dataset.doses == [0, 1, 10, 100, 1000][:expected]
        assert dataset.means == [10, 11, 14, 20, 30][:expected]

    def test_dose_units(self, bmd_data):
        # doses are filtered by the requested dose units
        for units in (bmd_data.dose_units, bmd_data.other_units):
            dataset = bmd_interface.build_dataset(bmd_data.continuous, units.id)
            assert dataset.num_dose_groups == 5

    def test_unreported_groups_excluded(self, bmd_data):
        dataset = bmd_interface.build_dataset(bmd_data.partial, bmd_data.dose_units.id)
        assert dataset.doses == [0, 1, 10, 100]
        assert dataset.num_dose_groups == 4

    @pytest.mark.parametrize("attr", ["not_reported"])
    def test_unsupported_data_type(self, bmd_data, attr):
        with pytest.raises(ValueError, match="Cannot create BMDS dataset"):
            bmd_interface.build_dataset(getattr(bmd_data, attr), bmd_data.dose_units.id)


@pytest.mark.django_db
class TestBuildAndExecute:
    @pytest.mark.parametrize(("attr", "n_models"), [("continuous", 7), ("dichotomous", 11)])
    def test_execute(self, bmd_data, attr, n_models):
        endpoint = getattr(bmd_data, attr)
        inputs = constants.BmdInputSettings.create_default(endpoint)
        session = bmd_interface.build_and_execute(endpoint, inputs)
        assert len(session.models) == n_models
        assert all(model.has_results for model in session.models)

    def test_doses_dropped(self, bmd_data):
        endpoint = bmd_data.continuous
        inputs = constants.BmdInputSettings.create_default(endpoint)
        inputs.settings.num_doses_dropped = 2
        session = bmd_interface.build_and_execute(endpoint, inputs)
        assert session.dataset.num_dose_groups == 3


@pytest.mark.django_db
class TestCreateReport:
    def test_report(self, executed):
        session = executed.get_session()
        export = bmd_interface.create_report(
            session,
            name="My Endpoint",
            url="https://example.com/bmd/session/1/",
            versions=executed.outputs["version"],
        )
        assert export.filename == "my-endpoint"
        text = "\n".join(p.text for p in export.docx.paragraphs)
        assert "My Endpoint" in text
        assert "Report Generated:" in text
        assert "Analysis URL:" in text
        assert "BMDS Version:" in text
        assert "pybmds" in text
