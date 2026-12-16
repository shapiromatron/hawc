from types import SimpleNamespace

from django.db.models import Max
from model_bakery import baker

from hawc.apps.vocab import constants
from hawc.apps.vocab.models import Term

T = constants.VocabularyTermType


def next_uid() -> int:
    return (Term.objects.aggregate(max=Max("uid"))["max"] or 0) + 1


def _build_chain(namespace: constants.VocabularyNamespace, chain: list[tuple]) -> SimpleNamespace:
    """Build a linear chain of terms; each term is the child of the previous term."""
    terms = SimpleNamespace()
    parent = None
    for term_type, name in chain:
        term = baker.make(
            "vocab.Term",
            uid=next_uid(),
            namespace=namespace,
            parent=parent,
            type=term_type,
            name=name,
            notes="",
            deprecated_on=None,
        )
        setattr(terms, term_type.name, term)
        parent = term
    return terms


def build_ehv_terms() -> SimpleNamespace:
    """Build a complete EHV hierarchy: system > organ > effect > effect subtype > endpoint name.

    Not a fixture, so that other apps can reuse it.
    """
    return _build_chain(
        constants.VocabularyNamespace.EHV,
        [
            (T.system, "Cardiovascular"),
            (T.organ, "Serum"),
            (T.effect, "Fatty Acids"),
            (T.effect_subtype, "Clinical Chemistry"),
            (T.endpoint_name, "Fatty Acid Balance"),
        ],
    )


def build_toxrefdb_terms() -> SimpleNamespace:
    """Build a complete ToxRefDB hierarchy; this vocabulary has no organ level."""
    return _build_chain(
        constants.VocabularyNamespace.ToxRefDB,
        [
            (T.system, "systemic"),
            (T.effect, "pathology microscopic"),
            (T.effect_subtype, "eye"),
            (T.endpoint_name, "dysplasia"),
        ],
    )
