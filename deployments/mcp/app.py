# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Shared Plane MCP server for the club.

Serves only the API key transport of plane-mcp-server, and refuses any key whose
owner is not an active member of the workspace named in X-Workspace-Slug.
"""

import hashlib
import os
import re
import time

import httpx
import plane_mcp.__main__  # noqa: F401  (sets up JSON logging)
import uvicorn
from fastmcp import FastMCP
from fastmcp.server.auth import TokenVerifier
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.dependencies import get_http_headers
from fastmcp.utilities.logging import get_logger
from plane_mcp.instructions import SERVER_INSTRUCTIONS
from plane_mcp.server import _configured
from starlette.responses import PlainTextResponse

logger = get_logger("plane_mcp.club")
PLANE_URL = os.environ["PLANE_INTERNAL_BASE_URL"].rstrip("/")
SLUG = re.compile(r"[A-Za-z0-9_-]{1,48}")
# Accepted (key hash, workspace) pairs. Saves the member's API rate limit; Plane
# still checks membership itself on every request a tool makes.
CACHE_SECONDS = 60
_accepted: dict[tuple[str, str], float] = {}


class WorkspaceMemberVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        slug = get_http_headers().get("x-workspace-slug", "")
        if not token or not SLUG.fullmatch(slug):
            logger.warning("Refused: missing key or invalid X-Workspace-Slug")
            return None
        cache_key = (hashlib.sha256(token.encode()).hexdigest(), slug)
        now = time.monotonic()
        if _accepted.get(cache_key, 0) > now:
            return self._access(token, slug)
        # Plane answers 200 here only for a valid key whose owner is an active
        # member (any role) of the workspace.
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"{PLANE_URL}/api/v1/workspaces/{slug}/projects/",
                    params={"per_page": 1},
                    headers={"X-Api-Key": token},
                )
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Refused: could not check membership (%s)", type(exc).__name__)
            return None
        if response.status_code != 200:
            logger.warning("Refused: Plane answered %s for workspace %s", response.status_code, slug)
            return None
        for key in [k for k, until in _accepted.items() if until <= now]:
            del _accepted[key]
        _accepted[cache_key] = now + CACHE_SECONDS
        return self._access(token, slug)

    @staticmethod
    def _access(token: str, slug: str) -> AccessToken:
        return AccessToken(
            token=token,
            client_id="plane_api_key",
            scopes=["read", "write"],
            expires_at=int(time.time()) + 3600,
            claims={"auth_method": "api_key_header", "workspace_slug": slug},
        )


mcp = _configured(
    FastMCP(
        "Dronolab Plane",
        instructions=SERVER_INSTRUCTIONS,
        auth=WorkspaceMemberVerifier(required_scopes=["read", "write"]),
    )
)


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_request):
    return PlainTextResponse("ok")


if __name__ == "__main__":
    uvicorn.run(mcp.http_app(path="/mcp", stateless_http=True), host="0.0.0.0", port=8211, access_log=False)
