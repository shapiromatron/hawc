from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from ..assessment.api import (
    AssessmentEditViewSet,
    AssessmentRootedTagTreeViewSet,
    BaseAssessmentViewSet,
    CleanupFieldsBaseViewSet,
    EditPermissionsCheckMixin,
)
from ..assessment.constants import AssessmentViewSetPermissions
from ..assessment.models import Assessment
from ..common.api import ReadWriteSerializerMixin
from ..common.api.utils import get_published_only
from ..common.renderers import PandasRenderers
from ..common.serializers import ExportQuerySerializer, UnusedSerializer
from . import exports, models, serializers


class IVAssessmentViewSet(BaseAssessmentViewSet):
    model = Assessment
    serializer_class = UnusedSerializer

    def get_endpoint_queryset(self, request):
        published_only = get_published_only(self.assessment, request)
        if published_only:
            return models.IVEndpoint.objects.published(self.assessment).order_by("id")
        return models.IVEndpoint.objects.get_qs(self.assessment).order_by("id")

    @action(
        detail=True,
        url_path="full-export",
        action_perms=AssessmentViewSetPermissions.CAN_VIEW_OBJECT,
        renderer_classes=PandasRenderers,
    )
    def full_export(self, request, pk):
        """
        Retrieve complete in vitro data

        By default only shows data from published studies. If the query param `unpublished=true`
        is present then results from all studies are shown.
        """
        self.get_object()
        ser = ExportQuerySerializer(data=request.query_params)
        ser.is_valid(raise_exception=True)
        self.object_list = self.get_endpoint_queryset(request)
        exporter = exports.DataPivotEndpoint(
            self.object_list, filename=f"{self.assessment}-invitro", assessment=self.assessment
        )
        return Response(exporter.build_export())


def check_study_editable(study, user):
    """Raise if the user cannot edit the study, for instance because it is locked."""
    if not study.user_can_edit_study(study.assessment, user):
        raise PermissionDenied()


class StudyEditPermissionsCheckMixin(EditPermissionsCheckMixin):
    """
    Also deny writes to locked studies, as the in vitro web views do.

    `EditPermissionsCheckMixin` checks assessment-level permissions only; a team member could
    otherwise edit a study that a project manager has locked.
    """

    def get_object_checks(self, serializer):
        objects = super().get_object_checks(serializer)
        for obj in objects:
            check_study_editable(obj.get_study(), self.request.user)
        return objects

    def perform_destroy(self, instance):
        check_study_editable(instance.get_study(), self.request.user)
        super().perform_destroy(instance)


class IVChemical(ReadWriteSerializerMixin, StudyEditPermissionsCheckMixin, AssessmentEditViewSet):
    edit_check_keys = ["study"]
    assessment_filter_args = "study__assessment"
    model = models.IVChemical
    read_serializer_class = serializers.IVChemicalSerializer
    write_serializer_class = serializers.IVChemicalWriteSerializer


class IVCellType(ReadWriteSerializerMixin, StudyEditPermissionsCheckMixin, AssessmentEditViewSet):
    edit_check_keys = ["study"]
    assessment_filter_args = "study__assessment"
    model = models.IVCellType
    read_serializer_class = serializers.IVCellTypeSerializer
    write_serializer_class = serializers.IVCellTypeWriteSerializer


class IVExperiment(ReadWriteSerializerMixin, StudyEditPermissionsCheckMixin, AssessmentEditViewSet):
    edit_check_keys = ["study"]
    assessment_filter_args = "study__assessment"
    model = models.IVExperiment
    read_serializer_class = serializers.IVExperimentSerializerFull
    write_serializer_class = serializers.IVExperimentWriteSerializer


class IVEndpointCategory(AssessmentRootedTagTreeViewSet):
    model = models.IVEndpointCategory
    serializer_class = serializers.IVEndpointCategorySerializer


class IVEndpoint(ReadWriteSerializerMixin, StudyEditPermissionsCheckMixin, AssessmentEditViewSet):
    edit_check_keys = ["experiment"]
    assessment_filter_args = "assessment"
    model = models.IVEndpoint
    read_serializer_class = serializers.IVEndpointSerializer
    write_serializer_class = serializers.IVEndpointWriteSerializer


class IVEndpointCleanup(CleanupFieldsBaseViewSet):
    serializer_class = serializers.IVEndpointCleanupFieldsSerializer
    model = models.IVEndpoint
    assessment_filter_args = "assessment"

    def get_queryset(self, *args, **kwargs):
        return super().get_queryset().select_related("experiment__study")


class IVChemicalCleanup(CleanupFieldsBaseViewSet):
    serializer_class = serializers.IVChemicalCleanupFieldsSerializer
    model = models.IVChemical
    assessment_filter_args = "study__assessment"

    def get_queryset(self, *args, **kwargs):
        return super().get_queryset().select_related("study")
