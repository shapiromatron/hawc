import pytest
from django.contrib.admin import site
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from reversion.models import Revision, Version

from hawc.apps.hawc_admin import admin


@pytest.mark.django_db
class TestRevisionAdmin:
    def test_changelist(self, version, roles, make_client):
        client = make_client(roles.admin)
        resp = client.get(reverse("admin:reversion_revision_changelist"))
        assert resp.status_code == 200
        assert b"Example comment" in resp.content

    def test_change_view(self, version, roles, make_client):
        client = make_client(roles.admin)
        url = reverse("admin:reversion_revision_change", args=(version.revision_id,))
        resp = client.get(url)
        assert resp.status_code == 200
        # versions are shown in an inline
        assert len(resp.context["inline_admin_formsets"]) == 1

    def test_filter_by_user(self, db, roles, make_client):
        baker.make("reversion.Revision", user=roles.admin, comment="by admin")
        baker.make("reversion.Revision", user=roles.staff, comment="by staff")
        client = make_client(roles.admin)
        url = reverse("admin:reversion_revision_changelist")
        resp = client.get(url, {"user__id__exact": roles.staff.id})
        assert resp.status_code == 200
        assert resp.context["cl"].result_count == 1
        assert resp.context["cl"].result_list[0].comment == "by staff"

    def test_read_only(self, version, roles, make_client):
        revision_admin = admin.RevisionAdmin(Revision, site)
        for method in (revision_admin.has_add_permission, revision_admin.has_delete_permission):
            assert method(None) is False
        assert revision_admin.has_change_permission(None) is False

    def test_cannot_delete(self, version, roles, make_client):
        client = make_client(roles.admin)
        url = reverse("admin:reversion_revision_delete", args=(version.revision_id,))
        assert client.post(url, {"post": "yes"}).status_code == 403
        assert Revision.objects.filter(id=version.revision_id).exists()

    def test_version_inline_read_only(self):
        inline = admin.VersionInline(Revision, site)
        assert inline.has_add_permission(None, None) is False
        assert inline.has_change_permission(None) is False
        assert inline.has_delete_permission(None) is False


@pytest.mark.django_db
class TestVersionAdmin:
    def test_changelist(self, version, roles, make_client):
        client = make_client(roles.admin)
        resp = client.get(reverse("admin:reversion_version_changelist"))
        assert resp.status_code == 200
        assert resp.context["cl"].result_count == 1

    def test_change_view(self, version, roles, make_client):
        client = make_client(roles.admin)
        resp = client.get(reverse("admin:reversion_version_change", args=(version.id,)))
        assert resp.status_code == 200

    def test_filter_by_content_type(self, version, roles, make_client):
        other = baker.make(
            "reversion.Version",
            revision=baker.make("reversion.Revision"),
            content_type=baker.make("contenttypes.ContentType"),
        )
        client = make_client(roles.admin)
        url = reverse("admin:reversion_version_changelist")
        resp = client.get(url, {"content_type__id__exact": other.content_type_id})
        assert [v.id for v in resp.context["cl"].result_list] == [other.id]

    def test_created_date(self, version):
        date = timezone.now() - timezone.timedelta(days=3)
        Revision.objects.filter(id=version.revision_id).update(date_created=date)
        version = Version.objects.get(id=version.id)
        version_admin = admin.VersionAdmin(Version, site)
        assert version_admin.get_created_date(version) == date

    def test_queryset_prefetches(self, version, roles, rf):
        request = rf.get("/")
        request.user = roles.admin
        version_admin = admin.VersionAdmin(Version, site)
        queryset = version_admin.get_queryset(request)
        with_related = queryset.query.select_related
        assert {"content_type", "revision"} <= set(with_related)

    def test_read_only(self):
        version_admin = admin.VersionAdmin(Version, site)
        assert version_admin.has_add_permission(None) is False
        assert version_admin.has_change_permission(None) is False
        assert version_admin.has_delete_permission(None) is False
