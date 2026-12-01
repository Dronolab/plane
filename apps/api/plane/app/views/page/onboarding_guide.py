# Dronolab: the public, read-only onboarding guide.
#
# One page, chosen by `manage.py dronolab_onboarding_guide --page <id>`, is readable without an
# account. The page id lives in an instance configuration row, so nothing a member can do in the
# app (naming, duplicating, publishing) makes another page public. Every other page keeps its
# permissions: these views never take a page id from the request.

# Django imports
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect

# Third party imports
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

# Module imports
from plane.app.views.base import BaseAPIView
from plane.db.models import FileAsset, Page
from plane.license.models import InstanceConfiguration
from plane.settings.storage import S3Storage
from plane.utils.dronolab import ONBOARDING_GUIDE_KEY, OPEN_WORKSPACE


def eligible_guide_pages():
    """Pages that may be published: live, public pages of a live project in the open workspace."""
    return Page.objects.filter(
        workspace__slug=OPEN_WORKSPACE,
        workspace__deleted_at__isnull=True,
        access=Page.PUBLIC_ACCESS,
        archived_at__isnull=True,
        project_pages__deleted_at__isnull=True,
        project_pages__project__deleted_at__isnull=True,
        project_pages__project__archived_at__isnull=True,
    ).distinct()


def get_guide_page():
    """The published guide, or None. Re-checked on every request, so making the page private,
    archiving it or deleting it unpublishes it at once."""
    page_id = InstanceConfiguration.objects.filter(key=ONBOARDING_GUIDE_KEY).values_list("value", flat=True).first()
    if not page_id:
        return None
    try:
        return eligible_guide_pages().filter(pk=page_id).first()
    except (ValidationError, ValueError):
        return None


class OnboardingGuideThrottle(AnonRateThrottle):
    # The default 30/minute per IP is too low for a classroom behind one school address.
    scope = "onboarding_guide"
    rate = "300/minute"


class OnboardingGuideBaseEndpoint(BaseAPIView):
    # No authentication: the answer is the same for everyone, signed in or not.
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [OnboardingGuideThrottle]
    http_method_names = ["get", "head", "options"]

    def not_found(self):
        return Response({"error": "The onboarding guide is not published."}, status=status.HTTP_404_NOT_FOUND)


class OnboardingGuideEndpoint(OnboardingGuideBaseEndpoint):
    def get(self, request):
        page = get_guide_page()
        if page is None:
            return self.not_found()
        response = Response(
            {
                "name": page.name,
                "description_html": page.description_html,
                "updated_at": page.updated_at,
            }
        )
        response["Cache-Control"] = "no-store"
        return response


class OnboardingGuideAssetEndpoint(OnboardingGuideBaseEndpoint):
    """Images placed in the guide; any other asset is a 404."""

    def get(self, request, asset_id):
        page = get_guide_page()
        if page is None:
            return self.not_found()
        asset = FileAsset.objects.filter(
            pk=asset_id,
            workspace_id=page.workspace_id,
            page_id=page.id,
            entity_type=FileAsset.EntityTypeContext.PAGE_DESCRIPTION,
            is_uploaded=True,
            is_deleted=False,
        ).first()
        # An image removed from the text stays bound to the page: only serve what the guide shows.
        if asset is None or str(asset.id) not in page.description_html:
            return Response({"error": "The requested asset could not be found."}, status=status.HTTP_404_NOT_FOUND)
        signed_url = S3Storage(request=request).generate_presigned_url(
            object_name=asset.asset.name,
            disposition="attachment",
            filename=asset.attributes.get("name"),
        )
        response = HttpResponseRedirect(signed_url)
        response["Cache-Control"] = "no-store"
        return response
