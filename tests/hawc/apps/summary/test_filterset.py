from types import SimpleNamespace

import pytest
from django.contrib.auth.models import AnonymousUser
from django.contrib.contenttypes.models import ContentType
from django.test import RequestFactory
from model_bakery import baker

from hawc.apps.assessment.constants import RobName
from hawc.apps.assessment.models import Label
from hawc.apps.summary import constants, filterset, models
from hawc.apps.summary.constants import VisualType


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


def make_label(assessment, name, parent=None, published=True) -> Label:
    parent = parent or Label.get_assessment_root(assessment.id)
    return parent.add_child(name=name, assessment_id=assessment.id, published=published)


def apply_label(instance, label):
    return baker.make(
        "assessment.LabeledItem",
        label=label,
        content_type=ContentType.objects.get_for_model(instance),
        object_id=instance.id,
    )


@pytest.fixture
def visuals(summary_data, make_visual):
    """A published prisma and an unpublished plotly visual."""
    return SimpleNamespace(
        prisma=make_visual(VisualType.PRISMA, title="Prisma diagram"),
        plotly=make_visual(VisualType.PLOTLY, title="Plotly chart", published=False),
    )


@pytest.fixture
def tables(summary_data):
    """The published generic table, and an unpublished evidence profile table."""
    unpublished = baker.make(
        "summary.SummaryTable",
        assessment=summary_data.assessment,
        title="Evidence profile",
        slug="evidence-profile",
        table_type=constants.TableType.EVIDENCE_PROFILE,
        published=False,
    )
    return SimpleNamespace(generic=summary_data.table, profile=unpublished)


@pytest.mark.django_db
class TestVisualFilterSet:
    def _filterset(self, summary_data, user, data=None):
        return filterset.VisualFilterSet(
            data=data or {},
            queryset=models.Visual.objects.all(),
            assessment=summary_data.assessment,
            request=_request(user),
        )

    def test_permissions(self, summary_data, summary_roles, visuals):
        # editors can see unpublished visuals
        for user in (summary_roles.pm, summary_roles.team):
            fs = self._filterset(summary_data, user)
            assert list(fs.qs) == [visuals.prisma, visuals.plotly]

        # others only see published visuals
        for user in (summary_roles.reviewer, AnonymousUser()):
            fs = self._filterset(summary_data, user)
            assert list(fs.qs) == [visuals.prisma]

    def test_other_assessment_excluded(self, summary_data, summary_roles, visuals):
        baker.make("summary.Visual", assessment=baker.make("assessment.Assessment"), settings={})
        fs = self._filterset(summary_data, summary_roles.pm)
        assert fs.qs.count() == 2

    def test_title(self, summary_data, summary_roles, visuals):
        fs = self._filterset(summary_data, summary_roles.pm, {"title": "chart"})
        assert list(fs.qs) == [visuals.plotly]

    def test_type(self, summary_data, summary_roles, visuals):
        fs = self._filterset(summary_data, summary_roles.pm, {"type": VisualType.PRISMA})
        assert list(fs.qs) == [visuals.prisma]

    def test_type_choices(self, summary_data, summary_roles, visuals):
        fs = self._filterset(summary_data, summary_roles.pm)
        assert list(fs.form.fields["type"].choices) == [
            ("", "All visual types"),
            (VisualType.PLOTLY.value, "plotly"),
            (VisualType.PRISMA.value, "PRISMA"),
        ]

    def test_type_choices_study_evaluation(self, summary_data, summary_roles, make_visual):
        make_visual(VisualType.ROB_HEATMAP)
        summary_data.assessment.rob_name = RobName.SE
        summary_data.assessment.save()
        fs = self._filterset(summary_data, summary_roles.pm)
        assert list(fs.form.fields["type"].choices)[1:] == [(2, "study evaluation heatmap")]

        summary_data.assessment.rob_name = RobName.ROB
        summary_data.assessment.save()
        fs = self._filterset(summary_data, summary_roles.pm)
        assert list(fs.form.fields["type"].choices)[1:] == [(2, "risk of bias heatmap")]

    @pytest.mark.parametrize(("published", "expected"), [("True", "prisma"), ("False", "plotly")])
    def test_published(self, summary_data, summary_roles, visuals, published, expected):
        fs = self._filterset(summary_data, summary_roles.pm, {"published": published})
        assert list(fs.qs) == [getattr(visuals, expected)]

    def test_label(self, summary_data, summary_roles, visuals):
        parent = make_label(summary_data.assessment, "Parent")
        child = make_label(summary_data.assessment, "Child", parent=parent)
        other = make_label(summary_data.assessment, "Other")
        apply_label(visuals.prisma, child)
        apply_label(visuals.plotly, other)

        # an item with a child label matches the parent label
        fs = self._filterset(summary_data, summary_roles.pm, {"label": [parent.id]})
        assert list(fs.qs) == [visuals.prisma]
        fs = self._filterset(summary_data, summary_roles.pm, {"label": [child.id]})
        assert list(fs.qs) == [visuals.prisma]
        fs = self._filterset(summary_data, summary_roles.pm, {"label": [other.id]})
        assert list(fs.qs) == [visuals.plotly]

        # all selected labels must be applied
        apply_label(visuals.prisma, other)
        fs = self._filterset(summary_data, summary_roles.pm, {"label": [child.id, other.id]})
        assert list(fs.qs) == [visuals.prisma]
        fs = self._filterset(summary_data, summary_roles.pm, {"label": [parent.id, other.id]})
        assert list(fs.qs) == [visuals.prisma]

    def test_label_unpublished(self, summary_data, summary_roles, visuals):
        public = make_label(summary_data.assessment, "Public")
        private = make_label(summary_data.assessment, "Private", published=False)
        apply_label(visuals.prisma, public)
        apply_label(visuals.prisma, private)

        # editors can see all labels
        fs = self._filterset(summary_data, summary_roles.team)
        assert [item.label for item in fs.qs[0].visible_labels] == [public, private]
        # other users can only see published labels
        fs = self._filterset(summary_data, summary_roles.reviewer)
        assert [item.label for item in fs.qs[0].visible_labels] == [public]

        # and non-editors cannot filter by unpublished labels
        fs = self._filterset(summary_data, summary_roles.reviewer, {"label": [public.id]})
        assert list(fs.qs) == [visuals.prisma]
        fs = self._filterset(summary_data, summary_roles.reviewer, {"label": [private.id]})
        assert not fs.form.is_valid()

    def test_label_unfiltered(self, summary_data, summary_roles, visuals):
        fs = self._filterset(summary_data, summary_roles.pm, {"label": []})
        assert fs.qs.count() == 2

    def test_form(self, summary_data, summary_roles, visuals):
        form = self._filterset(summary_data, summary_roles.pm).form
        assert form.fields["label"].widget.attrs["data-placeholder"] == "Labels"
        assert form.fields["label"].widget.attrs["size"] == 1


@pytest.mark.django_db
class TestSummaryTableFilterSet:
    def _filterset(self, summary_data, user, data=None):
        return filterset.SummaryTableFilterSet(
            data=data or {},
            queryset=models.SummaryTable.objects.all(),
            assessment=summary_data.assessment,
            request=_request(user),
        )

    def test_permissions(self, summary_data, summary_roles, tables):
        for user in (summary_roles.pm, summary_roles.team):
            fs = self._filterset(summary_data, user)
            assert list(fs.qs) == [tables.generic, tables.profile]

        for user in (summary_roles.reviewer, AnonymousUser()):
            fs = self._filterset(summary_data, user)
            assert list(fs.qs) == [tables.generic]

    def test_other_assessment_excluded(self, summary_data, summary_roles, tables):
        baker.make("summary.SummaryTable", assessment=baker.make("assessment.Assessment"))
        fs = self._filterset(summary_data, summary_roles.pm)
        assert fs.qs.count() == 2

    def test_title(self, summary_data, summary_roles, tables):
        fs = self._filterset(summary_data, summary_roles.pm, {"title": "evidence"})
        assert list(fs.qs) == [tables.profile]

    def test_type(self, summary_data, summary_roles, tables):
        data = {"type": constants.TableType.GENERIC}
        fs = self._filterset(summary_data, summary_roles.pm, data)
        assert list(fs.qs) == [tables.generic]

    def test_type_choices(self, summary_data, summary_roles, tables):
        fs = self._filterset(summary_data, summary_roles.pm)
        choices = list(fs.form.fields["type"].choices)
        assert choices == [("", "All table types"), (0, "Generic"), (1, "Evidence Profile")]

    @pytest.mark.parametrize(("published", "expected"), [("True", "generic"), ("False", "profile")])
    def test_published(self, summary_data, summary_roles, tables, published, expected):
        fs = self._filterset(summary_data, summary_roles.pm, {"published": published})
        assert list(fs.qs) == [getattr(tables, expected)]

    def test_label(self, summary_data, summary_roles, tables):
        parent = make_label(summary_data.assessment, "Parent")
        child = make_label(summary_data.assessment, "Child", parent=parent)
        other = make_label(summary_data.assessment, "Other")
        apply_label(tables.generic, child)
        apply_label(tables.profile, other)

        fs = self._filterset(summary_data, summary_roles.pm, {"label": [parent.id]})
        assert list(fs.qs) == [tables.generic]
        fs = self._filterset(summary_data, summary_roles.pm, {"label": [other.id]})
        assert list(fs.qs) == [tables.profile]

        apply_label(tables.generic, other)
        fs = self._filterset(summary_data, summary_roles.pm, {"label": [child.id, other.id]})
        assert list(fs.qs) == [tables.generic]

    def test_label_unpublished(self, summary_data, summary_roles, tables):
        public = make_label(summary_data.assessment, "Public")
        private = make_label(summary_data.assessment, "Private", published=False)
        apply_label(tables.generic, public)
        apply_label(tables.generic, private)

        fs = self._filterset(summary_data, summary_roles.team)
        assert [item.label for item in fs.qs[0].visible_labels] == [public, private]
        fs = self._filterset(summary_data, summary_roles.reviewer)
        assert [item.label for item in fs.qs[0].visible_labels] == [public]

        fs = self._filterset(summary_data, summary_roles.reviewer, {"label": [private.id]})
        assert not fs.form.is_valid()

    def test_label_unfiltered(self, summary_data, summary_roles, tables):
        fs = self._filterset(summary_data, summary_roles.pm, {"label": []})
        assert fs.qs.count() == 2

    def test_form(self, summary_data, summary_roles, tables):
        form = self._filterset(summary_data, summary_roles.pm).form
        attrs = form.fields["label"].widget.attrs
        assert attrs["data-placeholder"] == "Tables with label applied"
        assert attrs["size"] == 1
