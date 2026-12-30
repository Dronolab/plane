# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Shared Plane MCP server for the club.

Serves only the API key transport of plane-mcp-server, and refuses any key whose
owner is not an active member of the workspace named in X-Workspace-Slug.
"""

import hashlib
import json
import logging
import os
import re
import sys
import time

# plane-mcp-server logs request contents by default; it reads these on import.
os.environ["LOG_PAYLOADS"] = "false"
os.environ["LOG_USER_INFO"] = "false"

import httpx
import uvicorn
from cachetools import TTLCache
from fastmcp import FastMCP
from fastmcp.server.auth import TokenVerifier
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.dependencies import get_http_headers
from plane_mcp.__main__ import JSONFormatter
from plane_mcp.middleware import CoerceArguments, PlaneLoggingMiddleware, ValidateActionArguments
from plane_mcp.toolkit import StripOutputSchemas
from plane_mcp.tools import (
    cycle,
    intake,
    label,
    member,
    module,
    project,
    project_estimate,
    state,
    workitem,
    workitem_activity,
    workitem_comment,
    workitem_link,
    workitem_relation,
    workitem_type,
    workspace,
)
from starlette.responses import PlainTextResponse

PLANE_URL = os.environ["PLANE_INTERNAL_BASE_URL"].rstrip("/")
WORKSPACES = frozenset(s.strip() for s in os.environ["ALLOWED_WORKSPACES"].split(",") if s.strip())
API_KEY = re.compile(r"plane_api_[0-9a-f]{32}")
MAX_BODY_BYTES = 2 * 1024 * 1024
CACHE_SECONDS = 60

# The tools this Plane version has an API for. workitem_attachment is left out on
# purpose: it fetches any URL a caller gives it, before Plane checks permissions.
TOOLS = (
    cycle,
    intake,
    label,
    member,
    module,
    project,
    project_estimate,
    state,
    workitem,
    workitem_activity,
    workitem_comment,
    workitem_link,
    workitem_relation,
    workitem_type,
    workspace,
)


class PrivateFormatter(JSONFormatter):
    """Drop error text, which can quote a caller's arguments, and mask API keys."""

    def format(self, record: logging.LogRecord) -> str:
        entry = json.loads(super().format(record))
        entry.pop("error", None)
        return re.sub(r"plane_api_\w+", "<api key>", json.dumps(entry))


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(PrivateFormatter())
    for name, level in (("", logging.WARNING), ("fastmcp", logging.INFO)):
        target = logging.getLogger(name)
        target.handlers[:] = [handler]
        target.setLevel(level)
    logging.getLogger("fastmcp").propagate = False


configure_logging()
logger = logging.getLogger("fastmcp.plane_mcp.club")


class WorkspaceMemberVerifier(TokenVerifier):
    def __init__(self) -> None:
        super().__init__(required_scopes=["read", "write"])
        self._plane = httpx.AsyncClient(
            timeout=10, trust_env=False, limits=httpx.Limits(max_connections=10, max_keepalive_connections=5)
        )
        # Accepted (key hash, workspace) pairs, to save the member's API rate limit.
        # Plane still checks membership whenever a tool reads or changes its data.
        self._accepted: TTLCache = TTLCache(maxsize=1024, ttl=CACHE_SECONDS)

    async def verify_token(self, token: str) -> AccessToken | None:
        slug = get_http_headers().get("x-workspace-slug", "")
        # Settled here, without a request to Plane. Neither value is logged: a caller
        # may have put a key in the wrong header.
        if not API_KEY.fullmatch(token or "") or slug not in WORKSPACES:
            logger.warning("Refused: malformed key or unknown workspace")
            return None

        cache_key = (hashlib.sha256(token.encode()).hexdigest(), slug)
        if cache_key not in self._accepted:
            if not await self._is_member(token, slug):
                return None
            self._accepted[cache_key] = True

        return AccessToken(
            token=token,
            client_id="plane_api_key",
            scopes=["read", "write"],
            expires_at=int(time.time()) + 3600,
            claims={"auth_method": "api_key_header", "workspace_slug": slug},
        )

    async def _is_member(self, token: str, slug: str) -> bool:
        """Whether the key is valid and its owner an active member, in any role."""
        try:
            response = await self._plane.get(
                f"{PLANE_URL}/api/v1/workspaces/{slug}/projects/",
                params={"per_page": 1},
                headers={"X-Api-Key": token},
            )
        except httpx.HTTPError as exc:
            logger.warning("Refused: could not check membership (%s)", type(exc).__name__)
            return False
        # Plane applies its rate limit after the key and membership checks, so 429
        # means both passed. The tool call then reports the limit itself.
        if response.status_code in (200, 429):
            return True
        logger.warning("Refused: Plane answered %s for workspace %s", response.status_code, slug)
        return False


class LimitBody:
    """Refuse a request body that is too large or does not state its size."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            length = headers.get(b"content-length", b"")
            if b"transfer-encoding" in headers or (scope["method"] == "POST" and not length.isdigit()):
                return await PlainTextResponse("Content-Length required", 411)(scope, receive, send)
            if length.isdigit() and int(length) > MAX_BODY_BYTES:
                return await PlainTextResponse("Request too large", 413)(scope, receive, send)
        await self.app(scope, receive, send)


def build_server() -> FastMCP:
    mcp = FastMCP("Dronolab Plane", auth=WorkspaceMemberVerifier())
    mcp.add_middleware(PlaneLoggingMiddleware(include_payloads=False))
    mcp.add_middleware(CoerceArguments())
    mcp.add_middleware(ValidateActionArguments())
    for tool in TOOLS:
        tool.register(mcp)
    mcp.add_transform(StripOutputSchemas())

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(_request):
        return PlainTextResponse("ok")

    return mcp


if __name__ == "__main__":
    app = LimitBody(build_server().http_app(path="/mcp", stateless_http=True))
    uvicorn.run(app, host="0.0.0.0", port=8211, access_log=False, log_config=None, limit_concurrency=100)
