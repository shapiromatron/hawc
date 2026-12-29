import pytest
from django.urls import reverse
from model_bakery import baker

from hawc.apps.vocab import constants, models

from .data import next_uid

JSON = "?format=json"
CSV = "?format=csv"

EHV_TYPES = ["system", "organ", "effect", "effect-subtype", "endpoint-name"]
TOXREFDB_TYPES = ["system", "effect", "effect-subtype", "endpoint-name"]


def _term_payload(**kw) -> dict:
    return {"uid": next_uid(), "type": 1, "name": "new term"} | kw


@pytest.mark.django_db
class TestTermViewSetMixin:
    """Behavior shared by both vocabularies; parametrized by namespace."""

    @pytest.fixture(params=["ehv", "toxrefdb"])
    def vocab(self, request, ehv, toxrefdb):
        name = request.param
        return SimpleVocab(name, ehv if name == "ehv" else toxrefdb)

    def test_permissions(self, vocab, users, make_client):
        url = reverse(f"vocab:api:{vocab.name}-system")
        assert make_client(api=True).get(url).status_code == 403
        assert make_client(users.user, api=True).get(url).status_code == 200

    def test_term_lists(self, vocab, users, make_client):
        client = make_client(users.user, api=True)
        for term_type in vocab.types:
            attr = term_type.replace("-", "_")
            url = reverse(f"vocab:api:{vocab.name}-{term_type}")
            expected = getattr(vocab.terms, attr)
            assert client.get(url).json() == [{"id": expected.id, "name": expected.name}]

    def test_namespaces_isolated(self, vocab, users, make_client):
        # the other vocabulary's terms are never returned
        other = "toxrefdb" if vocab.name == "ehv" else "ehv"
        client = make_client(users.user, api=True)
        url = reverse(f"vocab:api:{vocab.name}-system")
        (term,) = client.get(url).json()
        other_url = reverse(f"vocab:api:{other}-system")
        (other_term,) = client.get(other_url).json()
        assert term["id"] != other_term["id"]

    def test_query_params(self, vocab, users, make_client):
        client = make_client(users.user, api=True)
        url = reverse(f"vocab:api:{vocab.name}-endpoint-name")
        term = vocab.terms.endpoint_name
        parent = vocab.terms.effect_subtype
        expected = [{"id": term.id, "name": term.name}]

        assert client.get(url + f"?term={term.name[:4].upper()}").json() == expected
        assert client.get(url + "?term=NONE").json() == []
        assert client.get(url + f"?parent={parent.id}").json() == expected
        assert client.get(url + f"?parent={vocab.terms.system.id}").json() == []
        assert client.get(url + "?parent=text").json() == expected  # invalid values are ignored
        assert client.get(url + "?limit=1").json() == expected

    def test_limit(self, vocab, users, make_client):
        baker.make(
            "vocab.Term",
            uid=next_uid(),
            namespace=vocab.terms.endpoint_name.namespace,
            parent=vocab.terms.effect_subtype,
            type=constants.VocabularyTermType.endpoint_name,
            name="Second",
        )
        client = make_client(users.user, api=True)
        url = reverse(f"vocab:api:{vocab.name}-endpoint-name")
        assert len(client.get(url).json()) == 2
        assert len(client.get(url + "?limit=1").json()) == 1

    def test_deprecated_excluded(self, vocab, users, make_client):
        term = vocab.terms.endpoint_name
        models.Term.objects.filter(id=term.id).update(deprecated_on="2020-01-01T00:00:00Z")
        client = make_client(users.user, api=True)
        assert client.get(reverse(f"vocab:api:{vocab.name}-endpoint-name")).json() == []

    def test_nested(self, vocab, make_client):
        # public; no authentication required
        url = reverse(f"vocab:api:{vocab.name}-nested") + CSV
        resp = make_client(api=True).get(url)
        assert resp.status_code == 200
        lines = resp.content.decode().strip().splitlines()
        assert len(lines) == 2
        assert lines[0].endswith("name_term_id,name")
        assert lines[1].endswith(f"{vocab.terms.endpoint_name.id},{vocab.terms.endpoint_name.name}")
        assert ("organ" in lines[0]) is (vocab.name == "ehv")

    def test_endpoint_name_lookup(self, vocab, users, make_client):
        term = vocab.terms.endpoint_name
        url = reverse(f"vocab:api:{vocab.name}-endpoint-name-lookup", args=(term.id,))
        assert make_client(api=True).get(url).status_code == 403
        resp = make_client(users.user, api=True).get(url)
        assert resp.status_code == 200
        assert resp.json() == term.inheritance()

    def test_endpoint_name_lookup_not_found(self, vocab, users, make_client):
        client = make_client(users.user, api=True)
        name = vocab.name
        # not an endpoint name
        url = reverse(f"vocab:api:{name}-endpoint-name-lookup", args=(vocab.terms.system.id,))
        assert client.get(url).status_code == 404
        # does not exist
        assert (
            client.get(reverse(f"vocab:api:{name}-endpoint-name-lookup", args=(0,))).status_code
            == 404
        )
        # deprecated
        term = vocab.terms.endpoint_name
        models.Term.objects.filter(id=term.id).update(deprecated_on="2020-01-01T00:00:00Z")
        url = reverse(f"vocab:api:{name}-endpoint-name-lookup", args=(term.id,))
        assert client.get(url).status_code == 404

    def test_endpoint_name_lookup_other_namespace(self, vocab, users, make_client):
        other = "toxrefdb" if vocab.name == "ehv" else "ehv"
        term = vocab.terms.endpoint_name
        url = reverse(f"vocab:api:{other}-endpoint-name-lookup", args=(term.id,))
        assert make_client(users.user, api=True).get(url).status_code == 404

    def test_related_entity(self, vocab, users, make_client):
        term = vocab.terms.endpoint_name
        url = reverse(f"vocab:api:{vocab.name}-related-entity", args=(term.id,))
        payload = {"ontology": 1, "uid": "C0015684", "notes": "my notes"}

        assert make_client(api=True).post(url, payload, format="json").status_code == 403

        client = make_client(users.user, api=True)
        resp = client.post(url, payload, format="json")
        assert resp.status_code == 201
        assert resp.json() == [{"id": term.id, "name": term.name}]
        entity = models.Entity.objects.get(uid="C0015684")
        relation = models.EntityTermRelation.objects.get(entity=entity, term=term)
        assert relation.notes == "my notes"

        # entities are reused; terms may be linked to multiple entities
        resp = client.post(url, payload | {"uid": "C2"}, format="json")
        assert resp.status_code == 201
        assert models.Entity.objects.count() == 2

        # an entity may be linked to multiple terms
        other = vocab.terms.system
        other_url = reverse(f"vocab:api:{vocab.name}-related-entity", args=(other.id,))
        resp = client.post(other_url, {"ontology": 1, "uid": "C2"}, format="json")
        assert resp.status_code == 201
        assert models.Entity.objects.count() == 2
        assert models.Entity.objects.get(uid="C2").terms.count() == 2

    def test_related_entity_invalid(self, vocab, users, make_client):
        term = vocab.terms.endpoint_name
        url = reverse(f"vocab:api:{vocab.name}-related-entity", args=(term.id,))
        client = make_client(users.user, api=True)
        resp = client.post(url, {"ontology": 99, "uid": "C1"}, format="json")
        assert resp.status_code == 400
        assert "ontology" in resp.json()
        assert models.Entity.objects.count() == 0

    def test_related_entity_other_namespace(self, vocab, users, make_client):
        other = "toxrefdb" if vocab.name == "ehv" else "ehv"
        term = vocab.terms.endpoint_name
        url = reverse(f"vocab:api:{other}-related-entity", args=(term.id,))
        resp = make_client(users.user, api=True).post(
            url, {"ontology": 1, "uid": "C1"}, format="json"
        )
        assert resp.status_code == 404


class SimpleVocab:
    def __init__(self, name, terms):
        self.name = name
        self.terms = terms
        self.types = EHV_TYPES if name == "ehv" else TOXREFDB_TYPES


@pytest.mark.django_db
class TestTermViewSet:
    def test_permissions(self, users, make_client):
        for name in ("bulk-create", "bulk-update"):
            url = reverse(f"vocab:api:term-{name}")
            method = "post" if name == "bulk-create" else "patch"
            for user, code in [(None, 403), (users.user, 403)]:
                client = make_client(user, api=True)
                assert getattr(client, method)(url, [], format="json").status_code == code
            client = make_client(users.admin, api=True)
            expected = 201 if name == "bulk-create" else 200
            assert getattr(client, method)(url, [], format="json").status_code == expected

    def test_bulk_create(self, ehv, users, make_client):
        url = reverse("vocab:api:term-bulk-create")
        client = make_client(users.admin, api=True)
        data = [
            _term_payload(uid=1001, name="term 1", notes="notes"),
            _term_payload(uid=1002, name="term 2", parent_id=ehv.system.id),
            _term_payload(uid=1003, name="term 3", deprecated=True),
        ]
        resp = client.post(url, data, format="json")
        assert resp.status_code == 201
        first, second, third = resp.json()
        assert first["notes"] == "notes"
        assert second["parent"] == ehv.system.id
        assert third["deprecated_on"] is not None
        assert models.Term.objects.count() == 8

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            ({}, {"non_field_errors": ['Expected a list of items but got type "dict".']}),
            (
                [{"id": 1, "uid": 100, "type": 1, "name": "name"}],
                {"non_field_errors": ["'id' is prohibited."]},
            ),
            (
                [{"uid": "slug", "type": 1, "name": "name"}],
                [{"uid": ["A valid integer is required."]}],
            ),
        ],
    )
    def test_bulk_create_invalid(self, users, make_client, data, expected):
        url = reverse("vocab:api:term-bulk-create")
        resp = make_client(users.admin, api=True).post(url, data, format="json")
        assert resp.status_code == 400
        assert resp.json() == expected
        assert models.Term.objects.count() == 0

    def test_bulk_create_atomic(self, ehv, users, make_client):
        url = reverse("vocab:api:term-bulk-create")
        data = [
            _term_payload(uid=1001),
            {"uid": ehv.system.uid, "type": 1, "name": "duplicate uid"},
        ]
        resp = make_client(users.admin, api=True).post(url, data, format="json")
        assert resp.status_code == 400
        assert models.Term.objects.count() == 5

    def test_bulk_update(self, ehv, users, make_client):
        url = reverse("vocab:api:term-bulk-update")
        data = [
            {"id": ehv.system.id, "uid": 9999},
            {"id": ehv.organ.id, "deprecated": True},
            {"id": ehv.effect.id},
        ]
        resp = make_client(users.admin, api=True).patch(url, data, format="json")
        assert resp.status_code == 200
        # the effect was not changed, so it is not returned
        assert [term["id"] for term in resp.json()] == [ehv.system.id, ehv.organ.id]
        ehv.system.refresh_from_db()
        ehv.organ.refresh_from_db()
        assert ehv.system.uid == 9999
        assert ehv.organ.deprecated_on is not None

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            ({}, {"non_field_errors": ['Expected a list of items but got type "dict".']}),
            ([{"name": "name"}], {"0": {"id": ["This field is required."]}}),
            ([{"id": 9999, "name": "name"}], {"non_field_errors": ["Invalid 'id's: 9999."]}),
            (
                ["not-a-dict"],
                {"0": {"non_field_errors": ["Invalid data. Expected a dictionary, but got str."]}},
            ),
            ([{"id": "str"}], {"0": {"id": ["A valid integer is required."]}}),
        ],
    )
    def test_bulk_update_invalid(self, ehv, users, make_client, data, expected):
        url = reverse("vocab:api:term-bulk-update")
        resp = make_client(users.admin, api=True).patch(url, data, format="json")
        assert resp.status_code == 400
        assert resp.json() == expected

    def test_bulk_update_invalid_choice(self, ehv, users, make_client):
        url = reverse("vocab:api:term-bulk-update")
        data = [{"id": ehv.system.id, "type": "one"}]
        resp = make_client(users.admin, api=True).patch(url, data, format="json")
        assert resp.status_code == 400
        assert resp.json() == [{"type": ['"one" is not a valid choice.']}]

    def test_uids(self, ehv, toxrefdb, users, make_client):
        url = reverse("vocab:api:term-uids")
        assert make_client(api=True).get(url).status_code == 403
        resp = make_client(users.user, api=True).get(url)
        assert resp.status_code == 200
        terms = list(models.Term.objects.values_list("id", "uid"))
        assert [tuple(row) for row in resp.json()] == terms
        assert len(terms) == 9

    def test_create(self, users, make_client):
        # single-term create is exposed by the create mixin
        url = reverse("vocab:api:term-list")
        resp = make_client(users.admin, api=True).post(url, _term_payload(), format="json")
        assert resp.status_code == 201
