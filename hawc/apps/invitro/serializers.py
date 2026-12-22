import json
import math
from typing import ClassVar

from django.db import models as django_models
from django.db import transaction
from rest_framework import serializers

from ..assessment.api.serializers import AssessmentRootedSerializer
from ..assessment.serializers import DSSToxSerializer, RelatedEffectTagSerializer
from ..common.api import DynamicFieldsMixin
from ..common.api.fields import RichTextMixin
from ..common.helper import SerializerHelper
from ..study.serializers import StudySerializer
from . import models


class IVCellTypeSerializer(serializers.ModelSerializer):
    title = serializers.CharField(source="__str__", read_only=True)
    url = serializers.CharField(source="get_absolute_url", read_only=True)
    url_update = serializers.CharField(source="get_update_url", read_only=True)
    url_delete = serializers.CharField(source="get_delete_url", read_only=True)
    sex_symbol = serializers.CharField(source="get_sex_symbol", read_only=True)
    culture_type = serializers.CharField(source="get_culture_type_display", read_only=True)
    sex = serializers.CharField(source="get_sex_display", read_only=True)

    class Meta:
        model = models.IVCellType
        fields = "__all__"


class IVExperimentSerializer(RichTextMixin, serializers.ModelSerializer):
    rich_text_fields = ("cell_notes", "dosing_notes")

    study = StudySerializer()
    cell_type = IVCellTypeSerializer()
    url = serializers.CharField(source="get_absolute_url", read_only=True)
    metabolic_activation = serializers.CharField(
        source="get_metabolic_activation_display", read_only=True
    )

    class Meta:
        model = models.IVExperiment
        fields = "__all__"
        depth = 1


class _IVChemicalSerializer(RichTextMixin, serializers.ModelSerializer):
    rich_text_fields = ("purity_confirmed_notes", "dilution_storage_notes")

    url = serializers.CharField(source="get_absolute_url", read_only=True)
    url_update = serializers.CharField(source="get_update_url", read_only=True)
    url_delete = serializers.CharField(source="get_delete_url", read_only=True)
    dtxsid = DSSToxSerializer()

    class Meta:
        model = models.IVChemical
        fields = "__all__"


class IVChemicalSerializer(_IVChemicalSerializer):
    study = StudySerializer()


class IVEndpointGroupSerializer(serializers.ModelSerializer):
    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret["difference_control"] = instance.get_difference_control_display()
        ret["difference_control_symbol"] = instance.difference_control_symbol
        ret["significant_control"] = instance.get_significant_control_display()
        ret["cytotoxicity_observed"] = instance.get_cytotoxicity_observed_display()
        ret["precipitation_observed"] = instance.get_precipitation_observed_display()
        return ret

    class Meta:
        model = models.IVEndpointGroup
        fields = "__all__"


class IVBenchmarkSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.IVBenchmark
        fields = "__all__"


class IVEndpointCategorySerializer(AssessmentRootedSerializer):
    parent = serializers.IntegerField(write_only=True, required=False)

    class Meta:
        model = models.IVEndpointCategory
        fields = ("id", "name", "parent")


class IVEndpointCategory(serializers.ModelSerializer):
    def to_representation(self, instance):
        return dict(names=instance.get_list_representation())

    class Meta:
        model = models.IVEndpointCategory
        fields = "__all__"


class IVEndpointSerializer(RichTextMixin, serializers.ModelSerializer):
    rich_text_fields = ("endpoint_notes", "result_notes")

    assessment = serializers.PrimaryKeyRelatedField(read_only=True)
    url = serializers.CharField(source="get_absolute_url", read_only=True)
    url_update = serializers.CharField(source="get_update_url", read_only=True)
    url_delete = serializers.CharField(source="get_delete_url", read_only=True)
    chemical = _IVChemicalSerializer()
    experiment = IVExperimentSerializer()
    groups = IVEndpointGroupSerializer(many=True)
    benchmarks = IVBenchmarkSerializer(many=True)
    category = IVEndpointCategory()
    effects = RelatedEffectTagSerializer(many=True)

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret["data_type"] = instance.get_data_type_display()
        ret["variance_type"] = instance.get_variance_type_display()
        ret["observation_time_units"] = instance.get_observation_time_units_display()
        ret["monotonicity"] = instance.get_monotonicity_display()
        ret["overall_pattern"] = instance.get_overall_pattern_display()
        ret["trend_test"] = instance.get_trend_test_display()
        ret["additional_fields"] = json.loads(instance.additional_fields)
        models.IVEndpointGroup.getStdevs(instance.variance_type, ret["groups"])
        models.IVEndpointGroup.percentControl(instance.data_type, ret["groups"])
        return ret

    class Meta:
        model = models.IVEndpoint
        fields = "__all__"


class MiniIVEndpointSerializer(RichTextMixin, serializers.ModelSerializer):
    rich_text_fields = ("endpoint_notes", "result_notes")

    experiment = serializers.PrimaryKeyRelatedField(read_only=True)
    chemical = _IVChemicalSerializer()
    groups = serializers.PrimaryKeyRelatedField(read_only=True, many=True)
    benchmarks = serializers.PrimaryKeyRelatedField(read_only=True, many=True)
    category = serializers.PrimaryKeyRelatedField(read_only=True)

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret["url"] = instance.get_absolute_url()
        return ret

    class Meta:
        model = models.IVEndpoint
        fields = "__all__"


class IVExperimentSerializerFull(IVExperimentSerializer):
    url_update = serializers.CharField(source="get_update_url", read_only=True)
    url_delete = serializers.CharField(source="get_delete_url", read_only=True)
    url_create_endpoint = serializers.CharField(source="get_endpoint_create_url", read_only=True)
    endpoints = MiniIVEndpointSerializer(many=True)


class IVEndpointCleanupFieldsSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    study_short_citation = serializers.SerializerMethodField()

    class Meta:
        model = models.IVEndpoint
        cleanup_fields = ("study_short_citation", *model.TEXT_CLEANUP_FIELDS)
        fields = (*cleanup_fields, "id")

    def get_study_short_citation(self, obj):
        return obj.experiment.study.short_citation


class IVChemicalCleanupFieldsSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    study_short_citation = serializers.SerializerMethodField()

    class Meta:
        model = models.IVChemical
        cleanup_fields = ("study_short_citation", *model.TEXT_CLEANUP_FIELDS)
        fields = (*cleanup_fields, "id")

    def get_study_short_citation(self, obj):
        return obj.study.short_citation


SerializerHelper.add_serializer(models.IVEndpoint, IVEndpointSerializer)


class FixedParentMixin:
    """
    Reject changes to the parent field on update.

    The web forms take the parent from the URL and never change it; moving a record to another
    parent would break the same-study links between in vitro records.
    """

    parent_field: ClassVar[str]

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if not hasattr(cls, "parent_field"):
            raise TypeError(f"{cls.__name__} must define parent_field")

    def validate(self, data):
        field = self.parent_field
        if self.instance is not None and field in data:
            if data[field] != getattr(self.instance, field):
                raise serializers.ValidationError({field: "Cannot be changed after creation."})
        return super().validate(data)


class IVChemicalWriteSerializer(RichTextMixin, FixedParentMixin, serializers.ModelSerializer):
    rich_text_fields = ("purity_confirmed_notes", "dilution_storage_notes")

    parent_field = "study"

    class Meta:
        model = models.IVChemical
        fields = "__all__"


class IVCellTypeWriteSerializer(FixedParentMixin, serializers.ModelSerializer):
    parent_field = "study"

    class Meta:
        model = models.IVCellType
        fields = "__all__"


class IVExperimentWriteSerializer(RichTextMixin, FixedParentMixin, serializers.ModelSerializer):
    rich_text_fields = ("cell_notes", "dosing_notes")

    parent_field = "study"

    def validate(self, data):
        data = super().validate(data)
        study = data.get("study", getattr(self.instance, "study", None))
        cell_type = data.get("cell_type", getattr(self.instance, "cell_type", None))
        if cell_type and study and cell_type.study_id != study.id:
            raise serializers.ValidationError({"cell_type": "Cell type must belong to the study."})
        return data

    class Meta:
        model = models.IVExperiment
        fields = "__all__"


class FiniteFloatField(serializers.FloatField):
    """Reject NaN and infinity, as form fields do; JSON responses cannot include them."""

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if not math.isfinite(value):
            self.fail("invalid")
        return value


class FiniteFloatModelSerializer(serializers.ModelSerializer):
    serializer_field_mapping = {
        **serializers.ModelSerializer.serializer_field_mapping,
        django_models.FloatField: FiniteFloatField,
    }


class IVEndpointGroupWriteSerializer(FiniteFloatModelSerializer):
    class Meta:
        model = models.IVEndpointGroup
        exclude = ("endpoint",)
        read_only_fields = ("dose_group_id",)


class IVBenchmarkWriteSerializer(FiniteFloatModelSerializer):
    class Meta:
        model = models.IVBenchmark
        exclude = ("endpoint",)


class IVEndpointWriteSerializer(RichTextMixin, FixedParentMixin, serializers.ModelSerializer):
    """
    Create or update an endpoint with its dose groups and benchmarks.

    Dose groups are numbered by their order in the payload, starting at zero, as in the web
    form; NOEL and LOEL refer to those numbers. Supplying `groups` or `benchmarks` on an update
    replaces the existing ones; dose groups keep their database IDs by position, so saved
    visualization settings that refer to them still apply.
    """

    rich_text_fields = ("endpoint_notes", "result_notes")

    parent_field = "experiment"

    assessment = serializers.PrimaryKeyRelatedField(read_only=True)
    effects = RelatedEffectTagSerializer(required=False, many=True)
    groups = IVEndpointGroupWriteSerializer(required=False, many=True)
    benchmarks = IVBenchmarkWriteSerializer(required=False, many=True)

    def _validate_complete(self, name, serializer_class, value):
        # a PATCH skips required fields of nested records too, but these lists replace records
        if self.partial:
            nested = serializer_class(data=self.initial_data.get(name), many=True)
            if not nested.is_valid():
                raise serializers.ValidationError(nested.errors)
        return value

    def validate_groups(self, value):
        return self._validate_complete("groups", IVEndpointGroupWriteSerializer, value)

    def validate_benchmarks(self, value):
        return self._validate_complete("benchmarks", IVBenchmarkWriteSerializer, value)

    def validate_additional_fields(self, value):
        # json.loads also reads NaN and infinity, which cannot be rendered in a response
        try:
            json.dumps(json.loads(value), allow_nan=False)
        except ValueError as err:
            raise serializers.ValidationError("Must be valid JSON.") from err
        return value

    def validate(self, data):
        data = super().validate(data)
        experiment = data.get("experiment", getattr(self.instance, "experiment", None))
        chemical = data.get("chemical", getattr(self.instance, "chemical", None))
        if chemical and experiment and chemical.study_id != experiment.study_id:
            raise serializers.ValidationError(
                {"chemical": "Chemical must belong to the experiment's study."}
            )

        category = data.get("category")
        if category is not None:
            categories = models.IVEndpointCategory.get_assessment_qs(experiment.study.assessment_id)
            if not categories.filter(id=category.id).exists():
                raise serializers.ValidationError(
                    {"category": "Category must belong to the experiment's assessment."}
                )

        if "groups" in data:
            valid_ids = list(range(len(data["groups"])))
        elif self.instance:
            # older data may have gaps or duplicates, so use the stored positions
            valid_ids = sorted(set(self.instance.groups.values_list("dose_group_id", flat=True)))
        else:
            valid_ids = []
        for field in ("NOEL", "LOEL"):
            if self.instance and field not in data and "groups" not in data:
                continue  # unchanged; don't block unrelated updates to older data
            value = data.get(field, getattr(self.instance, field, -999))
            if value != -999 and value not in valid_ids:
                raise serializers.ValidationError({field: f"Must be -999 or in {valid_ids}."})

        return data

    def _save_children(self, instance, groups, benchmarks):
        if groups is not None:
            # the database allows duplicate positions; reuse the first row at each position
            existing = {}
            for group in instance.groups.order_by("id"):
                existing.setdefault(group.dose_group_id, group)
            kept_ids = []
            for dose_group_id, data in enumerate(groups):
                group = models.IVEndpointGroup(
                    endpoint=instance, dose_group_id=dose_group_id, **data
                )
                if previous := existing.get(dose_group_id):
                    # overwrite every field, but keep the ID that visualizations refer to
                    group.id = previous.id
                group.save()
                kept_ids.append(group.id)
            instance.groups.exclude(id__in=kept_ids).delete()
        if benchmarks is not None:
            instance.benchmarks.all().delete()
            for benchmark in benchmarks:
                models.IVBenchmark.objects.create(endpoint=instance, **benchmark)

    @transaction.atomic
    def create(self, validated_data):
        groups = validated_data.pop("groups", [])
        benchmarks = validated_data.pop("benchmarks", [])
        effects = validated_data.pop("effects", [])
        validated_data["assessment"] = validated_data["experiment"].study.assessment
        instance = models.IVEndpoint.objects.create(**validated_data)
        self._save_children(instance, groups, benchmarks)
        instance.effects.set(effects)
        return instance

    @transaction.atomic
    def update(self, instance, validated_data):
        groups = validated_data.pop("groups", None)
        benchmarks = validated_data.pop("benchmarks", None)
        effects = validated_data.pop("effects", None)
        instance = super().update(instance, validated_data)
        self._save_children(instance, groups, benchmarks)
        if effects is not None:
            instance.effects.set(effects)
        return instance

    class Meta:
        model = models.IVEndpoint
        fields = "__all__"
