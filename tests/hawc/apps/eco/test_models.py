import pytest
from model_bakery import baker

from hawc.apps.eco import constants, models


@pytest.mark.django_db
class TestState:
    def test_str(self):
        state = baker.make("eco.State", code="NC", name="North Carolina")
        assert str(state) == "North Carolina"


@pytest.mark.django_db
class TestNestedTerm:
    def test_label_and_str(self, eco_terms):
        assert eco_terms.parent.label() == "Parent"
        assert str(eco_terms.parent) == "Parent"
        assert eco_terms.child.label() == "Parent > Child"
        assert str(eco_terms.child) == "Parent > Child"

    def test_nested_text(self, eco_terms):
        assert eco_terms.parent.nested_text == "Parent"
        assert eco_terms.child.nested_text == "━ Child"

    def test_as_dataframe(self, eco_terms):
        df = models.NestedTerm.as_dataframe()
        assert df.columns.tolist() == ["ID", "Depth", "Level 1", "Level 2"]
        assert df.to_dict("records") == [
            {"ID": eco_terms.other.id, "Depth": 1, "Level 1": "Other", "Level 2": "-"},
            {"ID": eco_terms.parent.id, "Depth": 1, "Level 1": "Parent", "Level 2": "-"},
            {"ID": eco_terms.child.id, "Depth": 2, "Level 1": "Parent", "Level 2": "Child"},
        ]


@pytest.mark.django_db
class TestVocab:
    def test_str(self):
        parent = baker.make("eco.Vocab", category=constants.VocabCategories.HABITAT, value="Parent")
        child = baker.make(
            "eco.Vocab",
            category=constants.VocabCategories.HABITAT,
            value="Child",
            parent=parent,
        )
        assert str(parent) == "Parent"
        assert str(child) == "Parent | Child"


@pytest.mark.django_db
class TestDesign:
    def test_str_and_relations(self, eco_data):
        design = eco_data.design
        assert str(design) == "Design 1"
        assert design.get_study() == eco_data.study
        assert design.get_assessment() == eco_data.assessment

    def test_urls(self, eco_data):
        pk = eco_data.design.pk
        assert eco_data.design.get_absolute_url() == f"/eco/design/{pk}/"
        assert eco_data.design.get_update_url() == f"/eco/design/{pk}/update/"
        assert eco_data.design.get_delete_url() == f"/eco/design/{pk}/delete/"

    def test_clone(self, eco_data):
        original_id = eco_data.design.id
        clone = eco_data.design.clone()
        assert clone.id != original_id
        assert clone.name == "Design 1 (2)"
        assert models.Design.objects.count() == 2


@pytest.mark.django_db
class TestCause:
    def test_str_and_relations(self, eco_data):
        item = eco_data.cause
        assert str(item) == item.name
        assert item.get_study() == eco_data.study
        assert item.get_assessment() == eco_data.assessment

    def test_clone(self, eco_data):
        item = eco_data.cause
        original_id = item.id
        clone = item.clone()
        assert clone.id != original_id
        assert clone.name.endswith("(2)")
        assert type(item).objects.count() == 2


class TestCauseEffect:
    def test_str_and_relations(self, eco_data):
        item = eco_data.effect
        assert str(item) == item.name
        assert item.get_study() == eco_data.study
        assert item.get_assessment() == eco_data.assessment

    def test_clone(self, eco_data):
        item = eco_data.effect
        original_id = item.id
        clone = item.clone()
        assert clone.id != original_id
        assert clone.name.endswith("(2)")
        assert type(item).objects.count() == 2


@pytest.mark.django_db
class TestResult:
    def test_str_and_relations(self, eco_data):
        result = eco_data.result
        assert str(result) == "Cause 1 | Effect 1"
        assert result.get_study() == eco_data.study
        assert result.get_assessment() == eco_data.assessment

    def test_clone(self, eco_data):
        result = eco_data.result
        original_id = result.id
        clone = result.clone()
        assert clone.id != original_id
        assert clone.sort_order == 1
        assert models.Result.objects.count() == 2

    def test_default_related(self, eco_data):
        defaults = eco_data.result.default_related()
        assert defaults == {
            "variability": eco_data.vocab.variability_na,
            "statistical_sig_type": eco_data.vocab.sig_na,
        }
