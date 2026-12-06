import json

import pytest
from django.core.exceptions import ValidationError
from model_bakery import baker

from hawc.apps.lit.models import ReferenceFilterTag
from hawc.apps.summary import constants, forms, models
from hawc.apps.summary.constants import StudyType, VisualType

from ..bmd.data import build_bmd_data
from .data import PLOTLY_SETTINGS, build_dataset, build_image


def visual_form(cls, summary_data, visual_type, evidence_type=StudyType.OTHER, data=None, **kw):
    return cls(
        data=data,
        parent=summary_data.assessment,
        visual_type=visual_type,
        evidence_type=evidence_type,
        **kw,
    )


@pytest.mark.django_db
class TestSummaryTableForm:
    def data(self, summary_data, **kw):
        data = dict(
            title="New table",
            slug="new-table",
            content=json.dumps(summary_data.table.content),
            published=True,
            caption="<p>A caption</p>",
        )
        data.update(kw)
        return data

    def test_create(self, summary_data):
        form = forms.SummaryTableForm(
            self.data(summary_data),
            parent=summary_data.assessment,
            table_type=constants.TableType.GENERIC,
        )
        assert form.is_valid(), form.errors
        # default instance is built for the table type
        assert form.instance.table_type == constants.TableType.GENERIC
        assert form.instance.assessment == summary_data.assessment
        table = form.save()
        assert table.title == "New table"
        assert table.assessment == summary_data.assessment

    def test_create_unbound(self, summary_data):
        form = forms.SummaryTableForm(
            parent=summary_data.assessment, table_type=constants.TableType.EVIDENCE_PROFILE
        )
        assert form.instance.table_type == constants.TableType.EVIDENCE_PROFILE
        assert form.instance.content == form.instance.get_content_schema_class().get_default_props()

    def test_initial(self, summary_data):
        # when copying, initial data are used for the instance
        initial = dict(
            title="Copy", slug="copy", content={"a": 1}, published=True, caption="Initial caption"
        )
        form = forms.SummaryTableForm(
            parent=summary_data.assessment,
            table_type=constants.TableType.GENERIC,
            initial=initial,
        )
        assert form.instance.title == "Copy"
        assert form.instance.slug == "copy"
        assert form.instance.content == {"a": 1}
        assert form.instance.published is True
        assert form.instance.caption == "Initial caption"

    def test_update(self, summary_data):
        form = forms.SummaryTableForm(
            self.data(summary_data, title="Table 1", slug="table-1", caption="Updated"),
            instance=summary_data.table,
            parent=summary_data.assessment,
        )
        assert form.is_valid(), form.errors
        assert form.save().caption == "Updated"

    @pytest.mark.parametrize("field", ["title", "slug"])
    def test_unique(self, summary_data, field):
        # creating a table with an existing title or slug is not allowed
        form = forms.SummaryTableForm(
            self.data(summary_data, **{field: summary_data.table.__dict__[field]}),
            parent=summary_data.assessment,
            table_type=constants.TableType.GENERIC,
        )
        assert not form.is_valid()
        assert field in form.errors

    def test_unique_other_assessment(self, summary_data):
        other = baker.make("assessment.Assessment")
        form = forms.SummaryTableForm(
            self.data(summary_data, title="Table 1", slug="table-1"),
            parent=other,
            table_type=constants.TableType.GENERIC,
        )
        assert form.is_valid(), form.errors


@pytest.mark.django_db
class TestSummaryTableSelectorForm:
    def test_valid(self, summary_data):
        form = forms.SummaryTableSelectorForm(
            {"table_type": "1"}, parent=summary_data.assessment, instance=None
        )
        assert form.is_valid()
        assert form.cleaned_data["table_type"] == 1

    def test_invalid(self, summary_data):
        form = forms.SummaryTableSelectorForm(
            {"table_type": "99"}, parent=summary_data.assessment, instance=None
        )
        assert not form.is_valid()
        assert "table_type" in form.errors

    def test_helper(self, summary_data):
        form = forms.SummaryTableSelectorForm(parent=summary_data.assessment, instance=None)
        assert form.helper.kwargs["legend_text"] == "Select table type"
        assert form.helper.kwargs["submit_text"] == "Create table"
        assert form.helper.kwargs["cancel_url"] == models.SummaryTable.get_list_url(
            summary_data.assessment.id
        )


@pytest.mark.django_db
class TestSummaryTableCopySelectorForm:
    def test_queryset(self, summary_data, summary_roles):
        other = baker.make("assessment.Assessment", name="Other")
        hidden = baker.make("summary.SummaryTable", assessment=other)
        form = forms.SummaryTableCopySelectorForm(
            parent=summary_data.assessment, user=summary_roles.team
        )
        assert list(form.fields["selector"].queryset) == [summary_data.table]
        label = form.fields["selector"].label_from_instance(summary_data.table)
        assert label == f"{summary_data.assessment} | {{Generic}} | Table 1"

        other.team_members.add(summary_roles.team)
        form = forms.SummaryTableCopySelectorForm(
            parent=summary_data.assessment, user=summary_roles.team
        )
        assert list(form.fields["selector"].queryset) == [hidden, summary_data.table]

    def test_urls(self, summary_data, summary_roles):
        form = forms.SummaryTableCopySelectorForm(
            {"selector": summary_data.table.id},
            parent=summary_data.assessment,
            user=summary_roles.team,
        )
        assert form.is_valid(), form.errors
        aid = summary_data.assessment.id
        assert form.get_success_url() == (
            f"/summary/assessment/{aid}/tables/0/create/?initial={summary_data.table.id}"
        )
        assert form.get_cancel_url() == f"/summary/assessment/{aid}/tables/"

    def test_not_clonable(self, summary_data, summary_roles):
        form = forms.SummaryTableCopySelectorForm(
            {"selector": summary_data.table.id},
            parent=summary_data.assessment,
            user=summary_roles.other,
        )
        assert not form.is_valid()


class TestGetVisualForm:
    @pytest.mark.parametrize(
        ("visual_type", "expected"),
        [
            (VisualType.BIOASSAY_AGGREGATION, forms.EndpointAggregationForm),
            (VisualType.BIOASSAY_CROSSVIEW, forms.CrossviewForm),
            (VisualType.ROB_HEATMAP, forms.RoBForm),
            (VisualType.ROB_BARCHART, forms.RoBForm),
            (VisualType.LITERATURE_TAGTREE, forms.TagtreeForm),
            (VisualType.EXTERNAL_SITE, forms.ExternalSiteForm),
            (VisualType.EXPLORE_HEATMAP, forms.ExploreHeatmapForm),
            (VisualType.PLOTLY, forms.PlotlyVisualForm),
            (VisualType.IMAGE, forms.ImageVisualForm),
            (VisualType.PRISMA, forms.PrismaVisualForm),
            (VisualType.DATA_PIVOT_QUERY, forms.DataPivotQueryForm),
            (VisualType.DATA_PIVOT_FILE, forms.DataPivotDatasetForm),
        ],
    )
    def test_mapping(self, visual_type, expected):
        assert forms.get_visual_form(visual_type) is expected

    def test_all_types_have_form(self):
        for visual_type in VisualType:
            assert issubclass(forms.get_visual_form(visual_type), forms.VisualForm)


@pytest.mark.django_db
class TestVisualForm:
    """Shared behavior of visual forms, tested using the PRISMA visual form."""

    def data(self, **kw):
        data = dict(
            title="A visual", slug="a-visual", settings='{"a": 1}', caption="", published=True
        )
        data.update(kw)
        return data

    def form(self, summary_data, data=None, **kw):
        return visual_form(forms.PrismaVisualForm, summary_data, VisualType.PRISMA, data=data, **kw)

    def test_init(self, summary_data):
        form = self.form(summary_data)
        assert form.instance.assessment == summary_data.assessment
        assert form.instance.visual_type == VisualType.PRISMA
        assert form.instance.evidence_type == StudyType.OTHER

    def test_init_visual_type_zero(self, summary_data):
        # visual type 0 is valid
        form = visual_form(
            forms.EndpointAggregationForm,
            summary_data,
            VisualType.BIOASSAY_AGGREGATION,
            StudyType.BIOASSAY,
        )
        assert form.instance.visual_type == 0

    def test_init_existing(self, summary_data, make_visual):
        visual = make_visual(VisualType.PRISMA)
        form = forms.PrismaVisualForm(instance=visual, parent=summary_data.assessment)
        assert form.instance.evidence_type == StudyType.OTHER
        assert form.instance.id == visual.id

    def test_helper_create(self, summary_data):
        form = visual_form(forms.PlotlyVisualForm, summary_data, VisualType.PLOTLY)
        assert form.helper.kwargs["legend_text"] == "Create new visualization"
        assert form.helper.kwargs["cancel_url"] == models.Visual.get_list_url(
            summary_data.assessment.id
        )
        assert form.helper.form_id == "visualForm"

    def test_helper_update(self, summary_data, make_visual):
        visual = make_visual(VisualType.PLOTLY)
        form = forms.PlotlyVisualForm(instance=visual, parent=summary_data.assessment)
        assert form.helper.kwargs["legend_text"] == "Update plotly"
        assert form.helper.kwargs["cancel_url"] == visual.get_absolute_url()

    def test_helper_no_submit_div(self, summary_data):
        helper = self.form(summary_data).helper
        assert "cancel_url" not in helper.kwargs

    def test_valid(self, summary_data):
        form = self.form(summary_data, self.data())
        assert form.is_valid(), form.errors
        visual = form.save()
        assert visual.assessment == summary_data.assessment
        assert visual.settings == {"a": 1}

    @pytest.mark.parametrize("field", ["title", "slug"])
    def test_unique(self, summary_data, make_visual, field):
        visual = make_visual(VisualType.PRISMA)
        form = self.form(summary_data, self.data(**{field: getattr(visual, field)}))
        assert not form.is_valid()
        assert field in form.errors

    def test_unique_allows_self(self, summary_data, make_visual):
        visual = make_visual(VisualType.PRISMA)
        form = forms.PrismaVisualForm(
            self.data(title=visual.title, slug=visual.slug),
            instance=visual,
            parent=summary_data.assessment,
        )
        assert form.is_valid(), form.errors

    def test_caption(self, summary_data):
        caption = '<p>Hello <script>alert("x")</script><b>world</b></p>'
        form = self.form(summary_data, self.data(caption=caption))
        assert form.is_valid(), form.errors
        assert "<script>" not in form.cleaned_data["caption"]
        assert "world" in form.cleaned_data["caption"]

    def test_caption_invalid_hyperlink(self, summary_data):
        caption = '<a href="https://example.com">link</a>'
        form = self.form(summary_data, self.data(caption=caption))
        assert not form.is_valid()
        assert "caption" in form.errors

    def test_update_form_config(self, summary_data):
        config = {}
        forms.VisualForm.update_form_config(self.form(summary_data), config)
        assert config == {}


@pytest.mark.django_db
class TestVisualSelectorForm:
    def form(self, summary_data, visual_type, data=None, user=None):
        return forms.VisualSelectorForm(
            data,
            parent=summary_data.assessment,
            visual_type=visual_type,
            queryset=models.Visual.objects.all(),
        )

    def test_data_pivot_fields(self, summary_data):
        for visual_type in (VisualType.DATA_PIVOT_QUERY, VisualType.DATA_PIVOT_FILE):
            assert "reset_row_overrides" in self.form(summary_data, visual_type).fields
        assert "reset_row_overrides" not in self.form(summary_data, VisualType.PRISMA).fields

    def test_success_url(self, summary_data, make_visual):
        aid = summary_data.assessment.id
        visual = make_visual(VisualType.DATA_PIVOT_FILE)
        form = self.form(
            summary_data,
            VisualType.DATA_PIVOT_FILE,
            {"selector": visual.id, "reset_row_overrides": "on"},
        )
        assert form.is_valid(), form.errors
        base = f"/summary/assessment/{aid}/visuals/{VisualType.DATA_PIVOT_FILE}/create/"
        assert form.get_success_url() == f"{base}?initial={visual.id}&reset_row_overrides=1"

        form = self.form(summary_data, VisualType.DATA_PIVOT_FILE, {"selector": visual.id})
        assert form.is_valid(), form.errors
        assert form.get_success_url() == f"{base}?initial={visual.id}"

    def test_non_data_pivot(self, summary_data, make_visual):
        visual = make_visual(VisualType.PRISMA)
        form = self.form(summary_data, VisualType.PRISMA, {"selector": visual.id})
        assert form.is_valid(), form.errors
        assert form.get_success_url().endswith(f"/{VisualType.PRISMA}/create/?initial={visual.id}")
        assert form.fields["selector"].label_from_instance(visual) == (
            f"{summary_data.assessment} | prisma"
        )

    def test_cancel_url(self, summary_data):
        form = self.form(summary_data, VisualType.PRISMA)
        assert form.get_cancel_url() == f"/summary/assessment/{summary_data.assessment.id}/visuals/"


@pytest.mark.django_db
class TestEndpointAggregationForm:
    def data(self, summary_data, **kw):
        bioassay = summary_data.bioassay
        data = dict(
            title="Aggregation",
            slug="aggregation",
            dose_units=bioassay.dose_units.id,
            endpoints=[bioassay.continuous.id, bioassay.dichotomous.id],
            caption="",
            published=True,
        )
        data.update(kw)
        return data

    def form(self, summary_data, data=None):
        return visual_form(
            forms.EndpointAggregationForm,
            summary_data,
            VisualType.BIOASSAY_AGGREGATION,
            StudyType.BIOASSAY,
            data,
        )

    def test_valid(self, summary_data):
        form = self.form(summary_data, self.data(summary_data))
        assert form.is_valid(), form.errors
        visual = form.save()
        assert {e.id for e in visual.endpoints.all()} == {
            summary_data.bioassay.continuous.id,
            summary_data.bioassay.dichotomous.id,
        }
        assert visual.dose_units == summary_data.bioassay.dose_units

    def test_querysets(self, summary_data):
        other = build_bmd_data()
        form = self.form(summary_data)
        endpoint_ids = {e.id for e in form.fields["endpoints"].queryset}
        assert endpoint_ids == {e.id for e in summary_data.bioassay.animal_group.endpoints.all()}
        assert other.continuous.id not in endpoint_ids
        assert set(form.fields["dose_units"].queryset) == {
            summary_data.bioassay.dose_units,
            summary_data.bioassay.other_units,
        }
        assert form.fields["dose_units"].required is True
        assert form.fields["endpoints"].widget.attrs["size"] == 20

    def test_required(self, summary_data):
        form = self.form(summary_data, self.data(summary_data, endpoints=[], dose_units=""))
        assert not form.is_valid()
        assert {"endpoints", "dose_units"} <= set(form.errors)

    def test_endpoint_from_other_assessment(self, summary_data):
        other = build_bmd_data()
        form = self.form(summary_data, self.data(summary_data, endpoints=[other.continuous.id]))
        assert not form.is_valid()
        assert "endpoints" in form.errors


@pytest.mark.django_db
class TestCrossviewForm:
    def data(self, summary_data, **kw):
        data = {
            "title": "Crossview",
            "slug": "crossview",
            "dose_units": summary_data.bioassay.dose_units.id,
            "settings": '{"a": 1}',
            "caption": "",
            "published": True,
            "prefilters-published_only": "on",
            "prefilters-systems": ["system-a"],
        }
        data.update(kw)
        return data

    def form(self, summary_data, data=None, **kw):
        return visual_form(
            forms.CrossviewForm,
            summary_data,
            VisualType.BIOASSAY_CROSSVIEW,
            StudyType.BIOASSAY,
            data,
            **kw,
        )

    def test_init(self, summary_data):
        form = self.form(summary_data)
        assert form.SUBMIT_DIV is False
        assert form.fields["dose_units"].required is True
        assert form.fields["dose_units"].empty_label is None
        assert form.prefilter_cls.__name__ == "BioassayEndpointPrefilter"
        assert isinstance(form.fields["prefilters"], forms.DynamicFormField)

    def test_prefilter_form(self, summary_data):
        form = self.form(summary_data)
        prefilter_form = form._get_prefilter_form(None, prefix="prefilters")
        assert prefilter_form.prefix == "prefilters"
        # choices are set from the database
        study_choices = {c[0] for c in prefilter_form.fields["studies"].choices}
        assert summary_data.study.id in study_choices

    def test_valid(self, summary_data):
        baker.make(
            "animal.Endpoint",
            assessment=summary_data.assessment,
            animal_group=summary_data.bioassay.animal_group,
            system="system-a",
        )
        form = self.form(summary_data, self.data(summary_data))
        assert form.is_valid(), form.errors
        visual = form.save()
        assert visual.prefilters["published_only"] is True
        assert visual.prefilters["systems"] == ["system-a"]
        assert visual.evidence_type == StudyType.BIOASSAY

    def test_dose_units_required(self, summary_data):
        form = self.form(summary_data, self.data(summary_data, dose_units=""))
        assert not form.is_valid()
        assert "dose_units" in form.errors

    def test_update_form_config(self, summary_data, make_visual):
        visual = make_visual(VisualType.BIOASSAY_CROSSVIEW, settings={"a": 1})
        form = forms.CrossviewForm(instance=visual, parent=summary_data.assessment)
        config = {}
        form.update_form_config(config)
        assert config == {"initial_settings": {"a": 1}}


@pytest.mark.django_db
class TestRoBForm:
    def data(self, **kw):
        data = {
            "title": "RoB",
            "slug": "rob",
            "settings": '{"included_metrics": []}',
            "caption": "",
            "published": True,
            "prefilters-published_only": "on",
        }
        data.update(kw)
        return data

    def form(self, summary_data, visual_type=VisualType.ROB_HEATMAP, data=None, **kw):
        return visual_form(forms.RoBForm, summary_data, visual_type, StudyType.BIOASSAY, data, **kw)

    @pytest.mark.parametrize("visual_type", [VisualType.ROB_HEATMAP, VisualType.ROB_BARCHART])
    def test_valid(self, summary_data, visual_type):
        form = self.form(summary_data, visual_type, self.data())
        assert form.is_valid(), form.errors
        visual = form.save()
        assert visual.visual_type == visual_type
        assert visual.prefilters["published_only"] is True
        assert form.prefilter_cls.__name__ == "BioassayStudyPrefilter"

    def test_prefilter_form(self, summary_data):
        form = self.form(summary_data)
        prefilter_form = form._get_prefilter_form(None, prefix="prefilters")
        study_choices = {c[0] for c in prefilter_form.fields["studies"].choices}
        assert study_choices == {summary_data.study.id}

    def test_invalid_prefilter(self, summary_data):
        # invalid prefilter values are dropped
        data = self.data(**{"prefilters-studies": ["nope"]})
        form = self.form(summary_data, data=data)
        assert form.is_valid(), form.errors
        assert "studies" not in form.cleaned_data["prefilters"]

    def test_update_form_config(self, summary_data, make_visual):
        visual = make_visual(VisualType.ROB_HEATMAP)
        form = forms.RoBForm(instance=visual, parent=summary_data.assessment)
        config = {}
        form.update_form_config(config)
        assert config["initial_settings"] == visual.settings
        assert [m["id"] for m in config["rob_config"]["metrics"]] == [summary_data.metric.id]
        assert [s["id"] for s in config["rob_config"]["scores"]] == [summary_data.score.id]


@pytest.mark.django_db
class TestTagtreeForm:
    def data(self, summary_data, **kw):
        root = ReferenceFilterTag.get_assessment_root(summary_data.assessment.id)
        data = dict(
            title="Tagtree",
            slug="tagtree",
            caption="",
            published=True,
            root_node=root.id,
            required_tags=[summary_data.tag.id],
            pruned_tags=[],
            hide_empty_tag_nodes="on",
            width=1000,
            height=600,
            show_legend="on",
        )
        data.update(kw)
        return data

    def form(self, summary_data, data=None, **kw):
        return visual_form(
            forms.TagtreeForm, summary_data, VisualType.LITERATURE_TAGTREE, data=data, **kw
        )

    def test_choices(self, summary_data):
        form = self.form(summary_data)
        root = ReferenceFilterTag.get_assessment_root(summary_data.assessment.id)
        root_choices = [c[0] for c in form.fields["root_node"].choices]
        assert root_choices[0] == root.id
        assert summary_data.tag.id in root_choices
        # the root cannot be required or hidden
        assert [c[0] for c in form.fields["required_tags"].choices] == root_choices[1:]
        assert [c[0] for c in form.fields["pruned_tags"].choices] == root_choices[1:]

    def test_valid(self, summary_data):
        form = self.form(summary_data, self.data(summary_data))
        assert form.is_valid(), form.errors
        visual = form.save()
        root = ReferenceFilterTag.get_assessment_root(summary_data.assessment.id)
        assert visual.settings == dict(
            root_node=root.id,
            required_tags=[summary_data.tag.id],
            pruned_tags=[],
            hide_empty_tag_nodes=True,
            width=1000,
            height=600,
            show_legend=True,
            show_counts=False,
        )

    @pytest.mark.parametrize(
        ("field", "value"), [("width", 100), ("width", 3000), ("height", 100), ("height", 5000)]
    )
    def test_size_limits(self, summary_data, field, value):
        form = self.form(summary_data, self.data(summary_data, **{field: value}))
        assert not form.is_valid()
        assert field in form.errors

    def test_invalid_root(self, summary_data):
        form = self.form(summary_data, self.data(summary_data, root_node=-1))
        assert not form.is_valid()
        assert "root_node" in form.errors

    def test_initial_from_settings(self, summary_data, make_visual):
        settings = dict(
            root_node=summary_data.tag.id,
            required_tags=[summary_data.tag.id],
            pruned_tags=[summary_data.tag.id],
            hide_empty_tag_nodes=True,
            width=900,
            height=700,
            show_legend=False,
            show_counts=True,
        )
        visual = make_visual(VisualType.LITERATURE_TAGTREE, settings=settings)
        form = forms.TagtreeForm(instance=visual, parent=summary_data.assessment)
        for key, value in settings.items():
            assert form.fields[key].initial == value

    def test_initial_defaults(self, summary_data):
        form = self.form(summary_data)
        assert form.fields["width"].initial == 1280
        assert form.fields["height"].initial == 800
        assert form.fields["show_legend"].initial is True
        assert form.fields["show_counts"].initial is True


@pytest.mark.django_db
class TestExternalSiteForm:
    URL = "https://public.tableau.com/views/Example/Overview?:showVizHome=no"

    def data(self, **kw):
        data = dict(
            title="External",
            slug="external",
            caption="",
            published=True,
            external_url=self.URL,
            filters='[{"field": "Category", "value": "Technology"}]',
        )
        data.update(kw)
        return data

    def form(self, summary_data, data=None, **kw):
        return visual_form(
            forms.ExternalSiteForm, summary_data, VisualType.EXTERNAL_SITE, data=data, **kw
        )

    def test_valid(self, summary_data):
        form = self.form(summary_data, self.data())
        assert form.is_valid(), form.errors
        visual = form.save()
        assert visual.settings == dict(
            external_url="https://public.tableau.com/views/Example/Overview",
            external_url_hostname="https://public.tableau.com",
            external_url_path="/views/Example/Overview",
            external_url_query_args=[":showVizHome=no", ":embed=y"],
            filters=[{"field": "Category", "value": "Technology"}],
        )

    def test_invalid_domain(self, summary_data):
        form = self.form(summary_data, self.data(external_url="https://example.com/views/a"))
        assert not form.is_valid()
        assert "not on the list of accepted domains" in form.errors["external_url"][0]

    @pytest.mark.parametrize("url", ["https://public.tableau.com", "https://public.tableau.com/"])
    def test_path_required(self, summary_data, url):
        form = self.form(summary_data, self.data(external_url=url))
        assert not form.is_valid()
        assert form.errors["external_url"] == ["A URL path must be specified."]

    @pytest.mark.parametrize("filters", ["not json", '{"field": "a"}', '[{"field": "a"}]'])
    def test_invalid_filters(self, summary_data, filters):
        form = self.form(summary_data, self.data(filters=filters))
        assert not form.is_valid()
        assert "filters" in form.errors

    def test_initial_from_settings(self, summary_data, make_visual):
        settings = dict(
            external_url=self.URL, filters=[{"field": "Category", "value": "Technology"}]
        )
        visual = make_visual(VisualType.EXTERNAL_SITE, settings=settings)
        form = forms.ExternalSiteForm(instance=visual, parent=summary_data.assessment)
        assert form.fields["external_url"].initial == self.URL
        assert json.loads(form.fields["filters"].initial) == settings["filters"]

    def test_initial_default(self, summary_data):
        form = self.form(summary_data)
        assert form.fields["filters"].initial == "[]"


@pytest.mark.django_db
class TestExploreHeatmapForm:
    def test_valid(self, summary_data):
        form = visual_form(
            forms.ExploreHeatmapForm,
            summary_data,
            VisualType.EXPLORE_HEATMAP,
            data=dict(title="Heatmap", slug="heatmap", settings='{"a": 1}', published=True),
        )
        assert form.SUBMIT_DIV is False
        assert form.is_valid(), form.errors
        assert form.save().visual_type == VisualType.EXPLORE_HEATMAP

    def test_update_form_config(self, summary_data, make_visual):
        visual = make_visual(VisualType.EXPLORE_HEATMAP, settings={"a": 1})
        form = forms.ExploreHeatmapForm(instance=visual, parent=summary_data.assessment)
        config = {}
        form.update_form_config(config)
        assert config == dict(
            initial_settings={"a": 1},
            api_heatmap_datasets=visual.get_api_heatmap_datasets(),
            clear_cache_url=summary_data.assessment.get_clear_cache_url(),
        )


@pytest.mark.django_db
class TestPlotlyVisualForm:
    def data(self, settings=None, **kw):
        data = dict(
            title="Plotly",
            slug="plotly",
            caption="",
            published=True,
            settings=json.dumps(PLOTLY_SETTINGS if settings is None else settings),
        )
        data.update(kw)
        return data

    def form(self, summary_data, data=None):
        return visual_form(forms.PlotlyVisualForm, summary_data, VisualType.PLOTLY, data=data)

    def test_labels(self, summary_data):
        form = self.form(summary_data)
        assert form.fields["settings"].label == "JSON configuration"
        assert "plotly.com" in form.fields["settings"].help_text

    def test_valid(self, summary_data):
        form = self.form(summary_data, self.data())
        assert form.is_valid(), form.errors
        assert form.save().settings == PLOTLY_SETTINGS

    def test_extra_removed(self, summary_data):
        settings = {
            "data": [
                {
                    "type": "scatter",
                    "x": [1],
                    "y": [2],
                    "hovertemplate": "%{x}<extra>trace 0</extra>",
                }
            ],
            "layout": {},
        }
        form = self.form(summary_data, self.data(settings))
        assert form.is_valid(), form.errors
        template = form.cleaned_data["settings"]["data"][0]["hovertemplate"]
        assert template == "%{x}trace 0"

    def test_invalid_json(self, summary_data):
        form = self.form(summary_data, self.data() | {"settings": "{not json"})
        assert not form.is_valid()
        assert "settings" in form.errors

    def test_empty(self, summary_data):
        # an empty configuration is invalid
        form = self.form(summary_data, self.data() | {"settings": "{}"})
        assert not form.is_valid()
        assert "settings" in form.errors

    def test_html_not_allowed(self, summary_data):
        settings = {"data": [{"type": "scatter", "text": ["<script>alert(1)</script>"]}]}
        form = self.form(summary_data, self.data(settings))
        assert not form.is_valid()
        assert "settings" in form.errors

    def test_invalid_figure(self, summary_data):
        form = self.form(summary_data, self.data({"data": [{"type": "nope"}]}))
        assert not form.is_valid()
        assert form.errors["settings"] == ["Invalid Plotly figure"]

    def test_clean_settings_empty(self, summary_data):
        # an empty configuration is also not allowed by the model field; guard against it directly
        form = self.form(summary_data)
        form.cleaned_data = {"settings": {}}
        with pytest.raises(ValidationError, match="Settings cannot be empty"):
            form.clean_settings()


class TestModelChoiceFields:
    @pytest.mark.django_db
    def test_summary_table(self, summary_data):
        field = forms.SummaryTableModelChoiceField(queryset=models.SummaryTable.objects.all())
        label = field.label_from_instance(summary_data.table)
        assert label == f"{summary_data.assessment}: [Generic] Table 1"

    @pytest.mark.django_db
    def test_visual(self, summary_data, make_visual):
        field = forms.VisualModelChoiceField(queryset=models.Visual.objects.all())
        label = field.label_from_instance(make_visual(VisualType.PRISMA))
        assert label == f"{summary_data.assessment}: [PRISMA] prisma"


@pytest.mark.django_db
class TestPrismaVisualForm:
    def test_valid(self, summary_data):
        form = visual_form(
            forms.PrismaVisualForm,
            summary_data,
            VisualType.PRISMA,
            data=dict(title="PRISMA", slug="prisma", settings='{"a": 1}', published=True),
        )
        assert form.SUBMIT_DIV is False
        assert form.is_valid(), form.errors

    def test_update_form_config(self, summary_data, make_visual):
        visual = make_visual(VisualType.PRISMA, settings={"a": 1})
        form = forms.PrismaVisualForm(instance=visual, parent=summary_data.assessment)
        config = {}
        form.update_form_config(config)
        assert config["initial_settings"] == {"a": 1}
        assert config["api_data_url"].endswith(
            f"/assessment/{summary_data.assessment.id}/json_data/"
        )


@pytest.mark.django_db
class TestImageVisualForm:
    def data(self, **kw):
        data = {
            "title": "Image",
            "slug": "image",
            "caption": "",
            "published": True,
            "settings-alt_text": "A description",
            "settings-max_width": 500,
        }
        data.update(kw)
        return data

    def form(self, summary_data, data=None, files=None):
        return visual_form(
            forms.ImageVisualForm, summary_data, VisualType.IMAGE, data=data, files=files
        )

    def test_valid(self, summary_data):
        form = self.form(summary_data, self.data(), {"image": build_image()})
        assert form.is_valid(), form.errors
        visual = form.save()
        assert visual.image.name.startswith("summary/visual/images/image")
        assert visual.settings == {"alt_text": "A description", "max_width": 500}

    def test_image_required(self, summary_data):
        form = self.form(summary_data, self.data(), {})
        assert not form.is_valid()
        assert "image" in form.errors

    def test_invalid_extension(self, summary_data):
        image = build_image(name="image.gif")
        form = self.form(summary_data, self.data(), {"image": image})
        assert not form.is_valid()
        assert "File extension must be one of" in form.errors["image"][0]

    @pytest.mark.parametrize("name", ["image.JPG", "image.jpeg", "image.PNG"])
    def test_valid_extensions(self, summary_data, name):
        form = self.form(summary_data, self.data(), {"image": build_image(name=name)})
        assert form.is_valid(), form.errors

    def test_too_small(self, summary_data):
        form = self.form(summary_data, self.data(), {"image": build_image(5)})
        assert not form.is_valid()
        assert form.errors["image"] == ["Image must be >10KB and <3 MB in size."]

    def test_too_large(self, summary_data):
        form = self.form(summary_data, self.data(), {"image": build_image(1200)})
        assert not form.is_valid()
        assert form.errors["image"] == ["Image must be >10KB and <3 MB in size."]

    def test_settings_alt_text_required(self, summary_data):
        data = self.data(**{"settings-alt_text": ""})
        form = self.form(summary_data, data, {"image": build_image()})
        assert not form.is_valid()
        assert "settings" in form.errors


class TestVisualSettingsForm:
    def test_fields(self):
        assert list(forms.VisualSettingsForm().fields) == ["settings"]

    @pytest.mark.django_db
    def test_save(self, summary_data, make_visual):
        visual = make_visual(VisualType.DATA_PIVOT_FILE)
        form = forms.VisualSettingsForm({"settings": '{"a": 2}'}, instance=visual)
        assert form.is_valid(), form.errors
        assert form.save().settings == {"a": 2}


@pytest.mark.django_db
class TestDataPivotDatasetForm:
    def data(self, dataset_id, **kw):
        data = dict(
            title="Data pivot",
            slug="data-pivot",
            published=True,
            dataset=dataset_id,
            caption="",
            settings="",
        )
        data.update(kw)
        return data

    def form(self, summary_data, data=None):
        return visual_form(
            forms.DataPivotDatasetForm, summary_data, VisualType.DATA_PIVOT_FILE, data=data
        )

    def test_dataset_queryset(self, summary_data):
        dataset = build_dataset(summary_data.assessment)
        build_dataset(baker.make("assessment.Assessment"))
        form = self.form(summary_data)
        assert list(form.fields["dataset"].queryset) == [dataset]
        assert form.fields["dataset"].required is True
        assert form.fields["dataset"].label_from_instance(dataset) == f"{dataset} (published)"
        dataset.published = False
        assert form.fields["dataset"].label_from_instance(dataset) == f"{dataset} (unpublished)"

    def test_valid_empty_settings(self, summary_data):
        dataset = build_dataset(summary_data.assessment)
        form = self.form(summary_data, self.data(dataset.id))
        assert form.is_valid(), form.errors
        assert form.save().settings == {}

    def test_dataset_required(self, summary_data):
        dataset = build_dataset(summary_data.assessment)
        form = self.form(summary_data, self.data(dataset.id, dataset=""))
        assert not form.is_valid()
        assert "dataset" in form.errors

    def test_dataset_other_assessment(self, summary_data):
        other = build_dataset(baker.make("assessment.Assessment"))
        form = self.form(summary_data, self.data(other.id))
        assert not form.is_valid()
        assert "dataset" in form.errors


@pytest.mark.django_db
class TestDataPivotQueryForm:
    def data(self, **kw):
        data = {
            "title": "Data pivot",
            "slug": "data-pivot",
            "settings": "",
            "caption": "",
            "published": True,
            "export_style": constants.ExportStyle.EXPORT_ENDPOINT,
            "preferred_units": "",
            "prefilters-published_only": "on",
            "prefilters-systems": ["system-a"],
        }
        data.update(kw)
        return data

    def form(self, summary_data, evidence_type=StudyType.BIOASSAY, data=None, **kw):
        return visual_form(
            forms.DataPivotQueryForm,
            summary_data,
            VisualType.DATA_PIVOT_QUERY,
            evidence_type,
            data,
            **kw,
        )

    def test_bioassay_fields(self, summary_data):
        form = self.form(summary_data)
        assert {"export_style", "preferred_units", "prefilters"} <= set(form.fields)
        assert form.fields["preferred_units"].required is False
        assert {u.id for u in form._preferred_units_qs} == {
            summary_data.bioassay.dose_units.id,
            summary_data.bioassay.other_units.id,
        }
        assert form.prefilter_cls.__name__ == "BioassayEndpointPrefilter"

    def test_in_vitro_fields(self, summary_data):
        form = self.form(summary_data, StudyType.IN_VITRO)
        assert "export_style" in form.fields
        assert "preferred_units" not in form.fields

    @pytest.mark.parametrize("evidence_type", [StudyType.EPI, StudyType.EPI_META, StudyType.ECO])
    def test_other_fields(self, summary_data, evidence_type):
        form = self.form(summary_data, evidence_type)
        assert "export_style" not in form.fields
        assert "preferred_units" not in form.fields

    def test_valid_bioassay(self, summary_data):
        summary_data.bioassay.continuous.system = "system-a"
        summary_data.bioassay.continuous.save()
        units = summary_data.bioassay.other_units
        data = self.data(preferred_units=f"{units.id}")
        form = self.form(summary_data, data=data)
        assert form.is_valid(), form.errors
        visual = form.save()
        assert visual.settings == {}
        assert visual.prefilters["export_style"] == constants.ExportStyle.EXPORT_ENDPOINT
        assert visual.prefilters["preferred_units"] == [units.id]
        assert visual.prefilters["prefilters"]["published_only"] is True
        assert visual.prefilters["prefilters"]["systems"] == ["system-a"]

    def test_valid_other_evidence(self, summary_data):
        data = self.data()
        data.pop("export_style")
        form = self.form(summary_data, StudyType.ECO, data)
        assert form.is_valid(), form.errors
        visual = form.save()
        # defaults are used for fields that are not shown
        assert visual.prefilters["export_style"] == constants.ExportStyle.EXPORT_GROUP
        assert visual.prefilters["preferred_units"] == []

    def test_invalid_export_style(self, summary_data):
        form = self.form(summary_data, data=self.data(export_style="99"))
        assert not form.is_valid()
        assert "export_style" in form.errors

    def test_initial_from_instance(self, summary_data, make_visual):
        units = summary_data.bioassay.dose_units
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            prefilters={
                "prefilters": {"published_only": True},
                "export_style": constants.ExportStyle.EXPORT_ENDPOINT,
                "preferred_units": [units.id],
            },
        )
        form = forms.DataPivotQueryForm(instance=visual, parent=summary_data.assessment)
        assert form.fields["export_style"].initial == constants.ExportStyle.EXPORT_ENDPOINT
        assert form.fields["preferred_units"].initial == [units.id]

    def test_prefilter_form_unpacks_saved_data(self, summary_data):
        form = self.form(summary_data)
        data = {"prefilters-prefilters": {"published_only": True, "systems": ["system-a"]}}
        prefilter_form = form._get_prefilter_form(data, prefix="prefilters")
        assert prefilter_form.data == {
            "prefilters-published_only": True,
            "prefilters-systems": ["system-a"],
        }
        # posted data is used as it is
        data = {"prefilters-published_only": True}
        assert form._get_prefilter_form(data, prefix="prefilters").data == data
        assert form._get_prefilter_form(None, prefix="prefilters").data == {}

    def test_update_form_config(self, summary_data, make_visual):
        units = summary_data.bioassay.dose_units
        visual = make_visual(
            VisualType.DATA_PIVOT_QUERY,
            prefilters={"prefilters": {}, "export_style": 0, "preferred_units": [units.id]},
        )
        form = forms.DataPivotQueryForm(instance=visual, parent=summary_data.assessment)
        config = {}
        form.update_form_config(config)
        assert config["preferred_units_initial"] == [units.id]
        assert {u["id"] for u in config["preferred_units"]} == {
            units.id,
            summary_data.bioassay.other_units.id,
        }

    def test_update_form_config_no_units(self, summary_data):
        form = self.form(summary_data, StudyType.ECO)
        config = {}
        form.update_form_config(config)
        assert config == {}


@pytest.mark.django_db
class TestSmartTagForm:
    def test_fields(self, summary_data):
        form = forms.SmartTagForm(assessment_id=summary_data.assessment.id)
        assert list(form.fields) == ["resource", "study", "endpoint", "visual"]
        assert [c[0] for c in form.fields["resource"].choices] == ["study", "endpoint", "visual"]

    def test_default_assessment(self):
        form = forms.SmartTagForm()
        assert list(form.fields) == ["resource", "study", "endpoint", "visual"]

    def test_valid(self, summary_data, make_visual):
        visual = make_visual(VisualType.PRISMA)
        form = forms.SmartTagForm(
            {
                "resource": "visual",
                "study": summary_data.study.id,
                "endpoint": summary_data.bioassay.continuous.id,
                "visual": visual.id,
            },
            assessment_id=summary_data.assessment.id,
        )
        assert form.is_valid(), form.errors
