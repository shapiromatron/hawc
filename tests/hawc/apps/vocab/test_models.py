import pandas as pd
import pytest
from django.utils import timezone
from model_bakery import baker

from hawc.apps.vocab import constants, models

from .data import next_uid


@pytest.mark.django_db
class TestTerm:
    def test_str_and_admin_url(self, ehv, toxrefdb):
        assert str(ehv.system) == "EHV::system::Cardiovascular"
        assert str(toxrefdb.effect_subtype) == "ToxRefDB::effect_subtype::eye"
        assert ehv.system.get_admin_edit_url() == f"/admin/vocab/term/{ehv.system.id}/change/"

    def test_deprecated(self, ehv):
        assert ehv.system.deprecated is False
        ehv.system.deprecated_on = timezone.now()
        assert ehv.system.deprecated is True

    def test_uid_unique(self, ehv):
        with pytest.raises(Exception, match="uid"):
            baker.make("vocab.Term", uid=ehv.system.uid, type=1)

    def test_cascade_delete(self, ehv):
        ehv.system.delete()
        assert models.Term.objects.count() == 0

    def test_inheritance_ehv(self, ehv):
        assert ehv.endpoint_name.inheritance() == {
            "system": "Cardiovascular",
            "organ": "Serum",
            "effect": "Fatty Acids",
            "effect_subtype": "Clinical Chemistry",
            "name": "Fatty Acid Balance",
            "system_term_id": ehv.system.id,
            "organ_term_id": ehv.organ.id,
            "effect_term_id": ehv.effect.id,
            "effect_subtype_term_id": ehv.effect_subtype.id,
            "name_term_id": ehv.endpoint_name.id,
        }

    def test_inheritance_toxrefdb(self, toxrefdb):
        assert toxrefdb.endpoint_name.inheritance() == {
            "system": "systemic",
            "organ": None,
            "effect": "pathology microscopic",
            "effect_subtype": "eye",
            "name": "dysplasia",
            "system_term_id": toxrefdb.system.id,
            "organ_term_id": None,
            "effect_term_id": toxrefdb.effect.id,
            "effect_subtype_term_id": toxrefdb.effect_subtype.id,
            "name_term_id": toxrefdb.endpoint_name.id,
        }

    def test_inheritance_invalid_namespace(self):
        with pytest.raises(ValueError, match="Invalid namespace: 99"):
            models.Term(namespace=99).inheritance()

    def test_ehv_dataframe(self, ehv):
        df = models.Term.ehv_dataframe()
        assert list(df.columns) == [
            "system_term_id",
            "system",
            "organ_term_id",
            "organ",
            "effect_term_id",
            "effect",
            "effect_subtype_term_id",
            "effect_subtype",
            "name_term_id",
            "name",
        ]
        assert df.to_dict("records") == [
            {
                "system_term_id": ehv.system.id,
                "system": "Cardiovascular",
                "organ_term_id": ehv.organ.id,
                "organ": "Serum",
                "effect_term_id": ehv.effect.id,
                "effect": "Fatty Acids",
                "effect_subtype_term_id": ehv.effect_subtype.id,
                "effect_subtype": "Clinical Chemistry",
                "name_term_id": ehv.endpoint_name.id,
                "name": "Fatty Acid Balance",
            }
        ]

    def test_toxrefdb_dataframe(self, toxrefdb):
        df = models.Term.toxrefdb_dataframe()
        assert list(df.columns) == [
            "system_term_id",
            "system",
            "effect_term_id",
            "effect",
            "effect_subtype_term_id",
            "effect_subtype",
            "name_term_id",
            "name",
        ]
        assert df["name"].tolist() == ["dysplasia"]
        assert df["name_term_id"].tolist() == [toxrefdb.endpoint_name.id]

    def test_deprecated_excluded(self, ehv):
        ehv.endpoint_name.deprecated_on = timezone.now()
        ehv.endpoint_name.save()
        assert len(models.Term.ehv_dataframe()) == 0

    def test_multiple_branches(self, ehv):
        sibling = baker.make(
            "vocab.Term",
            uid=next_uid(),
            namespace=constants.VocabularyNamespace.EHV,
            parent=ehv.effect_subtype,
            type=constants.VocabularyTermType.endpoint_name,
            name="Another endpoint",
        )
        df = models.Term.ehv_dataframe()
        assert df["name_term_id"].tolist() == [ehv.endpoint_name.id, sibling.id]

    @pytest.mark.parametrize(
        ("namespace", "fixture", "name"),
        [
            (constants.VocabularyNamespace.EHV, "ehv", "Fatty Acid Balance"),
            (constants.VocabularyNamespace.ToxRefDB, "toxrefdb", "dysplasia"),
        ],
    )
    def test_vocab_dataframe(self, request, namespace, fixture, name):
        request.getfixturevalue(fixture)
        df = models.Term.vocab_dataframe(namespace)
        assert isinstance(df, pd.DataFrame)
        assert df["name"].tolist() == [name]

    def test_empty(self, db):
        assert len(models.Term.ehv_dataframe()) == 0
        assert len(models.Term.toxrefdb_dataframe()) == 0


@pytest.mark.django_db
class TestEntity:
    def test_str_and_url(self):
        entity = baker.make("vocab.Entity", ontology=constants.Ontology.umls, uid="C0015684")
        assert str(entity) == "C0015684"
        assert entity.get_external_url() == (
            "https://ncim.nci.nih.gov/ncimbrowser/pages/concept_details.jsf"
            "?dictionary=NCI%20Metathesaurus&code=C0015684"
        )

    def test_unknown_ontology(self):
        with pytest.raises(ValueError, match="Unknown ontology type"):
            models.Entity(ontology=99, uid="x").get_external_url()

    def test_unique_together(self):
        baker.make("vocab.Entity", ontology=constants.Ontology.umls, uid="C1")
        with pytest.raises(Exception, match="unique"):
            baker.make("vocab.Entity", ontology=constants.Ontology.umls, uid="C1")


@pytest.mark.django_db
class TestEntityTermRelation:
    def test_str(self, ehv):
        entity = baker.make("vocab.Entity", ontology=constants.Ontology.umls, uid="C0015684")
        relation = models.EntityTermRelation.objects.create(entity=entity, term=ehv.endpoint_name)
        assert str(relation) == "EHV::endpoint_name::Fatty Acid Balance -> C0015684"
        assert list(entity.terms.all()) == [ehv.endpoint_name]
        assert list(ehv.endpoint_name.entities.all()) == [entity]
