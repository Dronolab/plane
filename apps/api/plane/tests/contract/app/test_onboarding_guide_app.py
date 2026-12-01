# Dronolab: the public onboarding guide serves one page, and nothing else, without an account.

import uuid
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.utils import timezone
from rest_framework import status

from plane.db.models import FileAsset, Page, Project, ProjectPage, User, Workspace
from plane.license.models import InstanceConfiguration
from plane.utils.dronolab import ONBOARDING_GUIDE_KEY, OPEN_WORKSPACE

URL = "/api/onboarding-guide/"


def _workspace(slug, owner):
    return Workspace.objects.create(name=slug, slug=slug, owner=owner)


def _page(workspace, owner, name="Guide", **kwargs):
    key = uuid.uuid4().hex[:8].upper()
    project = Project.objects.create(name=key, identifier=key, workspace=workspace)
    page = Page.objects.create(workspace=workspace, owned_by=owner, name=name, **kwargs)
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


def _asset(page, **kwargs):
    defaults = {
        "asset": "x/img.png",
        "attributes": {"name": "img.png"},
        "workspace": page.workspace,
        "page": page,
        "entity_type": FileAsset.EntityTypeContext.PAGE_DESCRIPTION,
        "is_uploaded": True,
    }
    return FileAsset.objects.create(**{**defaults, **kwargs})


def _show(page, *assets):
    Page.objects.filter(pk=page.pk).update(description_html="".join(f'<img src="{a.id}">' for a in assets))


def _publish(page):
    call_command("dronolab_onboarding_guide", page=str(page.id), stdout=StringIO())


@pytest.fixture(autouse=True)
def _no_throttle_carry_over():
    cache.clear()


@pytest.fixture
def owner(db):
    return User.objects.create(email=f"o-{uuid.uuid4().hex[:8]}@ens.etsmtl.ca", username=uuid.uuid4().hex[:8])


@pytest.fixture
def club(owner):
    return _workspace(OPEN_WORKSPACE, owner)


@pytest.fixture
def guide(club, owner):
    page = _page(club, owner, description_html="<p>Bienvenue</p>")
    _publish(page)
    return page


@pytest.mark.contract
@pytest.mark.django_db
class TestOnboardingGuide:
    def test_readable_without_account(self, api_client, guide):
        response = api_client.get(URL)

        assert response.status_code == status.HTTP_200_OK
        assert set(response.json()) == {"name", "description_html", "updated_at"}
        assert response.json()["description_html"] == "<p>Bienvenue</p>"
        assert response["Cache-Control"] == "no-store"

    def test_404_when_nothing_is_published(self, api_client, club, owner):
        _page(club, owner)

        assert api_client.get(URL).status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
    def test_read_only(self, api_client, guide, method):
        assert getattr(api_client, method)(URL, {}, format="json").status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_request_cannot_choose_the_page(self, api_client, guide, club, owner):
        other = _page(club, owner, name="Guide", description_html="<p>secret</p>")

        for params in ({"page": other.id}, {"page_id": other.id}, {"id": other.id}):
            assert api_client.get(URL, params).json()["description_html"] == "<p>Bienvenue</p>"

    @pytest.mark.parametrize(
        "change",
        [
            {"access": Page.PRIVATE_ACCESS},
            {"archived_at": timezone.now().date()},
            {"deleted_at": timezone.now()},
        ],
    )
    def test_unpublished_by_page_state(self, api_client, guide, change):
        Page.objects.filter(pk=guide.pk).update(**change)

        assert api_client.get(URL).status_code == status.HTTP_404_NOT_FOUND

    def test_unpublished_when_project_archived_or_page_unlinked(self, api_client, guide):
        Project.objects.update(archived_at=timezone.now())
        assert api_client.get(URL).status_code == status.HTTP_404_NOT_FOUND
        Project.objects.update(archived_at=None)
        assert api_client.get(URL).status_code == status.HTTP_200_OK
        ProjectPage.objects.update(deleted_at=timezone.now())
        assert api_client.get(URL).status_code == status.HTTP_404_NOT_FOUND

    def test_page_of_another_workspace_is_never_served(self, api_client, club, owner):
        page = _page(_workspace("dronolab-admin", owner), owner)
        InstanceConfiguration.objects.create(key=ONBOARDING_GUIDE_KEY, value=str(page.id), category="DRONOLAB")

        assert api_client.get(URL).status_code == status.HTTP_404_NOT_FOUND

    def test_invalid_configuration_is_404(self, api_client, club):
        InstanceConfiguration.objects.create(key=ONBOARDING_GUIDE_KEY, value="not-a-uuid", category="DRONOLAB")

        assert api_client.get(URL).status_code == status.HTTP_404_NOT_FOUND

    def test_normal_page_endpoint_still_needs_an_account(self, api_client, guide):
        project_id = ProjectPage.objects.get(page=guide).project_id
        response = api_client.get(f"/api/workspaces/{OPEN_WORKSPACE}/projects/{project_id}/pages/{guide.id}/")

        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


@pytest.mark.contract
@pytest.mark.django_db
class TestOnboardingGuideAssets:
    @pytest.fixture(autouse=True)
    def _storage(self):
        with patch("plane.app.views.page.onboarding_guide.S3Storage") as storage:
            storage.return_value.generate_presigned_url.return_value = "http://storage/img.png"
            yield

    def _get(self, client, asset):
        return client.get(f"{URL}assets/{asset.id}/")

    def test_guide_image_redirects_to_storage(self, api_client, guide):
        asset = _asset(guide)
        _show(guide, asset)

        response = self._get(api_client, asset)

        assert response.status_code == status.HTTP_302_FOUND
        assert response["Location"] == "http://storage/img.png"

    def test_image_no_longer_in_the_text_is_404(self, api_client, guide):
        assert self._get(api_client, _asset(guide)).status_code == status.HTTP_404_NOT_FOUND

    def test_other_assets_are_404_even_when_the_text_names_them(self, api_client, guide, club, owner):
        other_page = _asset(_page(club, owner, name="Other"))
        attachment = _asset(guide, entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT)
        pending = _asset(guide, is_uploaded=False)
        deleted = _asset(guide, is_deleted=True)
        _show(guide, other_page, attachment, pending, deleted)

        for asset in (other_page, attachment, pending, deleted):
            assert self._get(api_client, asset).status_code == status.HTTP_404_NOT_FOUND

    def test_404_when_unpublished(self, api_client, guide):
        asset = _asset(guide)
        _show(guide, asset)
        call_command("dronolab_onboarding_guide", unpublish=True, stdout=StringIO())

        assert self._get(api_client, asset).status_code == status.HTTP_404_NOT_FOUND
        assert api_client.get(URL).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.contract
@pytest.mark.django_db
class TestOnboardingGuideCommand:
    def test_rejects_private_foreign_and_unknown_pages(self, club, owner):
        private = _page(club, owner, name="Private", access=Page.PRIVATE_ACCESS)
        foreign = _page(_workspace("dronolab-admin", owner), owner, name="Foreign")

        for page_id in (private.id, foreign.id, uuid.uuid4(), "nope"):
            with pytest.raises(CommandError):
                call_command("dronolab_onboarding_guide", page=str(page_id))
        assert not InstanceConfiguration.objects.filter(key=ONBOARDING_GUIDE_KEY).exists()
