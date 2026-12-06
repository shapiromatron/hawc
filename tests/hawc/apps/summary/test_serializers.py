from types import SimpleNamespace

import pandas as pd
import pytest
from django.contrib.auth.models import AnonymousUser
from model_bakery import baker
from rest_framework.exceptions import ValidationError

from hawc.apps.summary import constants, models, serializers, table_serializers
from hawc.apps.summary.constants import StudyType, VisualType
from hawc.tools.tables.set.constants import DataSourceChoices


@pytest.mark.django_db
class TestCollectionVisualSerializer:
    def test_representation(self, summary_data, make_visual):
        visual = make_visual(VisualType.BIOASSAY_AGGREGATION)
        data = serializers.CollectionVisualSerializer(visual).data
        assert data["id"] == visual.id
        assert data["url"] == visual.get_absolute_url()
        assert data["data_url"] == visual.get_data_url()
        assert data["visual_type"] == "animal bioassay endpoint aggregation"
        assert "endpoints" not in data


@pytest.mark.django_db
class TestVisualSerializer:
    def test_aggregation(self, summary_data, make_visual):
        visual = make_visual(VisualType.BIOASSAY_AGGREGATION)
        data = serializers.VisualSerializer(visual).data
        assert data["assessment_name"] == str(summary_data.assessment)
        assert data["assessment_rob_name"] == "Risk of bias"
        assert data["visual_type"] == "animal bioassay endpoint aggregation"
        assert data["url"] == visual.get_absolute_url()
        assert data["url_update"] == visual.get_update_url()
        assert data["url_delete"] == visual.get_delete_url()
        assert data["data_url"] == visual.get_data_url()
        assert data["label_htmx"].endswith(f"/{visual.id}/?action=label")
        assert data["label_indicators_htmx"].endswith(f"/{visual.id}/?action=label_indicators")
        assert {e["id"] for e in data["endpoints"]} == {
            summary_data.bioassay.continuous.id,
            summary_data.bioassay.dichotomous.id,
        }
        assert data["studies"] == []
        assert "rob_settings" not in data

    @pytest.mark.parametrize("visual_type", [VisualType.ROB_HEATMAP, VisualType.ROB_BARCHART])
    def test_rob(self, summary_data, make_visual, visual_type):
        visual = make_visual(visual_type)
        data = serializers.VisualSerializer(visual).data
        assert data["rob_settings"]["assessment_id"] == summary_data.assessment.id
        assert [s["id"] for s in data["studies"]] == [summary_data.study.id]
        assert data["endpoints"] == []

    def test_unsaved(self, summary_data):
        # unsaved visuals do not have urls
        visual = models.Visual(
            assessment=summary_data.assessment,
            visual_type=VisualType.PRISMA,
            evidence_type=StudyType.OTHER,
        )
        data = serializers.VisualSerializer(visual).data
        assert data["visual_type"] == "PRISMA"
        assert "url" not in data
        assert "data_url" not in data

    def test_validate(self, summary_data):
        data = {"visual_type": VisualType.PRISMA, "evidence_type": StudyType.OTHER}
        assert serializers.VisualSerializer().validate(data) == data

        data = {"visual_type": VisualType.PRISMA, "evidence_type": StudyType.BIOASSAY}
        with pytest.raises(ValidationError) as exc:
            serializers.VisualSerializer().validate(data)
        assert "evidence_type" in exc.value.detail

    def test_is_valid(self, summary_data):
        payload = {
            "assessment": summary_data.assessment.id,
            "title": "A visual",
            "slug": "a-visual",
            "visual_type": VisualType.PRISMA,
            "evidence_type": StudyType.OTHER,
            "settings": {},
            "prefilters": {},
        }
        assert serializers.VisualSerializer(data=payload).is_valid()
        payload["evidence_type"] = StudyType.ECO
        ser = serializers.VisualSerializer(data=payload)
        assert not ser.is_valid()
        assert "evidence_type" in ser.errors

    def test_registered(self, summary_data, make_visual):
        # registered with the serializer helper, used by other apps to serialize visuals
        from hawc.apps.common.helper import SerializerHelper

        visual = make_visual(VisualType.PRISMA)
        data = SerializerHelper.get_serialized(visual, json=False)
        assert data["id"] == visual.id
        assert data["url"] == visual.get_absolute_url()


@pytest.mark.django_db
class TestSummaryTableSerializer:
    def test_representation(self, summary_data):
        table = summary_data.table
        data = serializers.SummaryTableSerializer(table).data
        assert data["id"] == table.id
        assert data["url"] == table.get_absolute_url()
        assert data["content"] == table.content

    def test_representation_unsaved(self, summary_data):
        instance = models.SummaryTable.build_default(
            summary_data.assessment.id, constants.TableType.GENERIC
        )
        assert "url" not in serializers.SummaryTableSerializer(instance).data

    def test_validate(self, summary_data):
        payload = {
            "assessment": summary_data.assessment.id,
            "title": "New table",
            "slug": "new-table",
            "table_type": constants.TableType.GENERIC,
            "content": summary_data.table.content,
        }
        assert serializers.SummaryTableSerializer(data=payload).is_valid()

        payload["content"] = {"rows": "invalid"}
        ser = serializers.SummaryTableSerializer(data=payload)
        assert not ser.is_valid()
        assert "content" in ser.errors


ANIMAL = DataSourceChoices.Animal.value


def study_evaluation(assessment, **kw):
    data = {"assessment_id": assessment.id, "data_source": "study", "published_only": False}
    data.update(kw)
    return data


def validated(assessment, user=None, **kw):
    context = {"request": SimpleNamespace(user=user)} if user else {}
    ser = table_serializers.StudyEvaluationSerializer(
        data=study_evaluation(assessment, **kw), context=context
    )
    assert ser.is_valid(), ser.errors
    return ser


@pytest.mark.django_db
class TestSummaryTableDataSerializer:
    def test_study_evaluation(self, summary_data):
        data = {"table_type": constants.TableType.STUDY_EVALUATION}
        data.update(study_evaluation(summary_data.assessment, published_only=True))
        ser = table_serializers.SummaryTableDataSerializer(data=data)
        assert ser.is_valid(), ser.errors
        assert ser.cache_key == (
            "table-type-2-data-source-DataSourceChoices.Study-published-only-True"
        )
        result = ser.get_data()
        assert set(result) == {"data", "rob"}
        assert [row["study_id"] for row in result["data"]] == [summary_data.study.id]

    def test_study_evaluation_invalid(self, summary_data):
        data = {"table_type": constants.TableType.STUDY_EVALUATION, "data_source": "nope"}
        ser = table_serializers.SummaryTableDataSerializer(data=data)
        assert not ser.is_valid()
        assert "data_source" in ser.errors

    def test_other_table_types(self):
        ser = table_serializers.SummaryTableDataSerializer(
            data={"table_type": constants.TableType.GENERIC}
        )
        assert ser.is_valid()
        assert ser.get_data() is None

    def test_invalid_table_type(self):
        ser = table_serializers.SummaryTableDataSerializer(data={"table_type": 99})
        assert not ser.is_valid()
        assert "table_type" in ser.errors


@pytest.mark.django_db
class TestStudyEvaluationSerializer:
    def test_validate_permissions(self, summary_data, summary_roles):
        assessment = summary_data.assessment

        # unpublished data can only be requested by reviewers or higher
        for user in (summary_roles.reviewer, summary_roles.team, summary_roles.pm):
            assert validated(assessment, user=user, published_only=False)

        for user in (summary_roles.other, AnonymousUser()):
            ser = table_serializers.StudyEvaluationSerializer(
                data=study_evaluation(assessment, published_only=False),
                context={"request": SimpleNamespace(user=user)},
            )
            assert not ser.is_valid()
            assert "published_only" in ser.errors

        # anyone can request published data
        assert validated(assessment, user=summary_roles.other, published_only=True)

    def test_validate_data_source(self, summary_data):
        ser = validated(summary_data.assessment, data_source=DataSourceChoices.Animal.value)
        assert ser.validated_data["data_source"] == DataSourceChoices.Animal

    def test_cache_key(self, summary_data):
        key = validated(summary_data.assessment, published_only=True).cache_key
        assert key == "data-source-DataSourceChoices.Study-published-only-True"
        key = validated(summary_data.assessment, published_only=False).cache_key
        assert key == "data-source-DataSourceChoices.Study-published-only-False"

    def test_study_data(self, summary_data):
        unpublished = baker.make(
            "study.Study", assessment=summary_data.assessment, published=False, bioassay=True
        )
        ser = validated(summary_data.assessment, published_only=False)
        df = ser.get_dfs()["data"]
        assert list(df.columns) == ["type", "id", "study_id", "study_short_citation"]
        assert set(df["id"]) == {summary_data.study.id, unpublished.id}
        assert set(df["type"]) == {"study"}

        ser = validated(summary_data.assessment, published_only=True)
        assert list(ser.get_dfs()["data"]["id"]) == [summary_data.study.id]

    def test_rob_data(self, summary_data, materialized_views):
        materialized_views()
        df = validated(summary_data.assessment).get_dfs()["rob"]
        assert list(df["score_id"]) == [summary_data.score.id]
        assert list(df["metric_id"]) == [summary_data.metric.id]
        assert list(df["score_score"]) == [17]

    def test_animal_data(self, summary_data):
        bioassay = summary_data.bioassay
        ser = validated(summary_data.assessment, data_source=ANIMAL)
        df = ser.get_dfs()["data"]

        types = df.groupby("type")["id"].apply(set).to_dict()
        assert types == {
            "study": {summary_data.study.id},
            "experiment": {bioassay.experiment.id},
            "animal_group": {bioassay.animal_group.id},
        }

        group = df[df["type"] == "animal_group"].iloc[0]
        # doses are aggregated by unit
        assert group["animal_group_doses"] == {
            "mg/kg-day": {"0, 1, 10, 100, 1000"},
            "ppm": {"0, 1, 10, 100, 1000"},
        }
        assert group["animal_group_name"] == bioassay.animal_group.name
        # other fields are aggregated into a delimited string
        assert group["endpoint_name"] == "; ".join(
            sorted(bioassay.animal_group.endpoints.values_list("name", flat=True))
        )
        # id fields which are more specific than the row are dropped
        study = df[df["type"] == "study"].iloc[0]
        assert "endpoint_id" not in df.columns
        assert pd.isna(study["experiment_id"]) and pd.isna(study["animal_group_id"])

    def test_animal_data_only_bioassay(self, summary_data):
        baker.make("study.Study", assessment=summary_data.assessment, in_vitro=True)
        df = validated(summary_data.assessment, data_source=ANIMAL).get_dfs()["data"]
        assert set(df.loc[df["type"] == "study", "id"]) == {summary_data.study.id}

    def test_aggregate_empty(self, summary_data):
        ser = validated(summary_data.assessment, data_source=ANIMAL)
        assert ser._aggregate(pd.Series([], name="endpoint_name", dtype=object)) is None

    def test_aggregate_custom_other_series(self, summary_data):
        ser = validated(summary_data.assessment, data_source=ANIMAL)
        assert ser._aggregate_custom(pd.Series([{"a": 1}], name="other")) is None

    def test_get_data(self, summary_data):
        data = validated(summary_data.assessment, data_source=ANIMAL).get_data()
        assert set(data) == {"data", "rob"}
        assert {row["type"] for row in data["data"]} == {"study", "experiment", "animal_group"}


@pytest.mark.django_db
class TestAnimalGroupSerializer:
    def test_fields(self, summary_data):
        group = summary_data.bioassay.animal_group
        data = table_serializers.AnimalGroupSerializer(group).data
        assert data["id"] == group.id
        assert data["doses"] == {
            "mg/kg-day": "0, 1, 10, 100, 1000",
            "ppm": "0, 1, 10, 100, 1000",
        }
        assert data["route_of_exposure"] == group.dosing_regime.get_route_of_exposure_display()
        assert data["description"].endswith(f"({group.sex_symbol})")

    def test_treatment_period(self, summary_data):
        group = summary_data.bioassay.animal_group
        group.experiment.type = "Ac"
        group.dosing_regime.duration_exposure_text = ""
        period = table_serializers.AnimalGroupSerializer(group).data["treatment_period"]
        assert "(" not in period
        assert period.startswith("Acute")

        # exposure duration text is appended
        group.dosing_regime.duration_exposure_text = "5 days"
        period = table_serializers.AnimalGroupSerializer(group).data["treatment_period"]
        assert period.endswith("(5 days)")

    def test_description_generation(self, summary_data):
        group = summary_data.bioassay.animal_group
        group.generation = "F1"
        description = table_serializers.AnimalGroupSerializer(group).data["description"]
        assert description.startswith(f"F1 {group.species.name}")
