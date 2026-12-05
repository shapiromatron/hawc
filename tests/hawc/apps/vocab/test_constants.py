import pytest

from hawc.apps.vocab import constants


class TestVocabularyNamespace:
    def test_display_choices(self):
        assert constants.VocabularyNamespace.display_choices() == [
            (1, "EPA Environmental health vocabulary"),
            (2, "EPA ToxRefDB vocabulary"),
        ]

    @pytest.mark.parametrize(
        ("namespace", "name", "url"),
        [
            (
                constants.VocabularyNamespace.EHV,
                "EPA Environmental health vocabulary",
                "/vocab/ehv/",
            ),
            (
                constants.VocabularyNamespace.ToxRefDB,
                "EPA ToxRefDB vocabulary",
                "/vocab/toxrefdb/",
            ),
        ],
    )
    def test_display(self, namespace, name, url):
        assert namespace.display_name == name
        assert namespace.display_url == url


class TestVocabularyTermType:
    def test_value_to_text_field(self):
        assert constants.VocabularyTermType.value_to_text_field() == {
            1: "system",
            2: "organ",
            3: "effect",
            4: "effect_subtype",
            5: "name",
        }

    def test_value_to_term_field(self):
        assert constants.VocabularyTermType.value_to_term_field() == {
            1: "system_term_id",
            2: "organ_term_id",
            3: "effect_term_id",
            4: "effect_subtype_term_id",
            5: "name_term_id",
        }
