import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestUDFAdmin:
    @pytest.mark.parametrize(
        "model",
        ["userdefinedform", "modelbinding", "tagbinding", "tagudfcontent", "modeludfcontent"],
    )
    def test_changelist(self, udf_data, udf_roles, model, make_client):
        client = make_client(udf_roles.admin)
        assert client.get(reverse(f"admin:udf_{model}_changelist")).status_code == 200

    @pytest.mark.parametrize(
        ("model", "attr"),
        [
            ("userdefinedform", "form"),
            ("modelbinding", "model_binding"),
            ("tagbinding", "tag_binding"),
            ("tagudfcontent", "tag_content"),
            ("modeludfcontent", "model_content"),
        ],
    )
    def test_change_form(self, udf_data, udf_roles, model, attr, make_client):
        client = make_client(udf_roles.admin)
        obj = getattr(udf_data, attr)
        assert client.get(reverse(f"admin:udf_{model}_change", args=(obj.pk,))).status_code == 200

    def test_changelist_filter(self, udf_data, udf_roles, make_client):
        url = reverse("admin:udf_userdefinedform_changelist") + "?deprecated__exact=1"
        resp = make_client(udf_roles.admin).get(url)
        assert resp.status_code == 200
        assert list(resp.context["cl"].result_list) == []

    def test_form_delete_not_allowed(self, udf_data, udf_roles, make_client):
        url = reverse("admin:udf_userdefinedform_delete", args=(udf_data.form.pk,))
        assert make_client(udf_roles.admin).get(url).status_code == 403

    def test_non_staff_denied(self, udf_data, udf_roles, make_client):
        resp = make_client(udf_roles.pm).get(reverse("admin:udf_userdefinedform_changelist"))
        assert resp.status_code == 302  # redirected to admin login
