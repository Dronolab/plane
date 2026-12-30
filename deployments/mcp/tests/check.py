# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Access checks, run by run.sh against a throwaway Plane. Exits 1 if any fails."""

import asyncio
import json
import sys

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

SEED = json.loads(sys.argv[1])
KEYS, PROJECTS = SEED["keys"], SEED["projects"]
URL = "http://mcptest-mcp:8211/mcp"
OPEN, ADMIN = "dronolab", "dronolab-admin"
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}
failures = 0


def check(name, passed, detail=""):
    global failures
    failures += not passed
    print("PASS" if passed else "FAIL", name, "" if passed else str(detail)[:300])


def auth(key, slug):
    return {"Authorization": f"Bearer {key}", "X-Workspace-Slug": slug}


def status(headers, path="", **body):
    headers = {"Accept": "application/json, text/event-stream", **headers}
    return httpx.post(URL + path, headers=headers, **(body or {"json": INITIALIZE})).status_code


def connect(who, slug):
    return Client(StreamableHttpTransport(URL, headers=auth(KEYS[who], slug)))


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments, raise_on_error=False)
    return result.is_error, " ".join(getattr(part, "text", "") for part in result.content)


async def main():
    refused = {
        "no key": {"X-Workspace-Slug": OPEN},
        "malformed key": auth("plane_api_fake", OPEN),
        "well-formed fake key": auth("plane_api_" + "0" * 32, OPEN),
        "no workspace": {"Authorization": f"Bearer {KEYS['owner']}"},
        "path in workspace": auth(KEYS["member"], f"{OPEN}/../{ADMIN}"),
        "unknown workspace": auth(KEYS["owner"], "nope"),
        "swapped headers": auth(OPEN, KEYS["owner"]),
        "unaccepted account": auth(KEYS["unaccepted"], OPEN),
        "unaccepted account, admin workspace": auth(KEYS["unaccepted"], ADMIN),
        "member, admin workspace": auth(KEYS["member"], ADMIN),
        "guest, admin workspace": auth(KEYS["guest"], ADMIN),
        "expired key": auth(KEYS["expired"], OPEN),
        "deactivated account": auth(KEYS["deactivated"], OPEN),
    }
    for name, headers in refused.items():
        code = status(headers)
        check(f"refused: {name}", code == 401, code)
    for who, slug in (("owner", OPEN), ("owner", ADMIN), ("member", OPEN), ("guest", OPEN), ("removed", OPEN)):
        code = status(auth(KEYS[who], slug))
        check(f"accepted: {who}, {slug}", code == 200, code)

    def key(who):
        return {"Authorization": f"Bearer {KEYS[who]}"}

    for name, headers, path, expected in (
        ("accepted: member, workspace in URL", key("member"), f"/{OPEN}", 200),
        ("accepted: owner, admin workspace in URL", key("owner"), f"/{ADMIN}", 200),
        ("refused: member, admin workspace in URL", key("member"), f"/{ADMIN}", 401),
        ("refused: URL wins over the header", auth(KEYS["member"], OPEN), f"/{ADMIN}", 401),
        ("refused: unaccepted account, workspace in URL", key("unaccepted"), f"/{OPEN}", 401),
        ("refused: no key, workspace in URL", {}, f"/{OPEN}", 401),
        ("refused: unknown workspace in URL", key("owner"), "/nope", 404),
    ):
        code = status(headers, path)
        check(name, code == expected, code)
    by_url = StreamableHttpTransport(f"{URL}/{ADMIN}", headers=key("owner"))
    async with Client(by_url) as client:
        error, text = await call(client, "project", action="list")
        check("workspace in URL lists that workspace", not error and f"of {ADMIN}" in text, text)

    code = status(auth(KEYS["member"], OPEN), content=b"x" * (2 * 1024 * 1024 + 1))
    check("refused: body too large", code == 413, code)
    typed = {**auth(KEYS["member"], OPEN), "Content-Type": "application/json"}
    code = status(typed, content=iter([json.dumps(INITIALIZE).encode()]))
    check("accepted: small chunked body", code == 200, code)
    code = status(typed, content=(b"x" * 65536 for _ in range(33)))
    check("refused: chunked body too large", code == 413, code)

    # Each reaches a different log line in the libraries; run.sh looks for LEAKMARK.
    for body in (
        {"jsonrpc": "2.0", "method": "notifications/LEAKMARK", "params": {"text": "LEAKMARK"}},
        {"jsonrpc": "2.0", "id": 2, "method": "LEAKMARK", "params": {"text": "LEAKMARK"}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "workitem", "arguments": "LEAKMARK"}},
        {"LEAKMARK": "LEAKMARK"},
    ):
        status(typed, json=body)

    async with connect("member", OPEN) as client:
        tools = {tool.name for tool in await client.list_tools()}
        check("tasks offered, attachments not", "workitem" in tools and "workitem_attachment" not in tools, tools)
        for name in ("workitem_attachment", "upload_work_item_attachment_from_url"):
            error, text = await call(client, name, action="upload_from_url", url="http://mcptest-db")
            check(f"cannot call {name}", error and "Unknown tool" in text, text)

        error, text = await call(client, "project", action="list")
        check("lists own workspace only", not error and f"of {OPEN}" in text and ADMIN not in text, text)
        error, text = await call(client, "workitem", action="create", project_id=PROJECTS[OPEN], name="Test task")
        check("creates a task", not error and "Test task" in text, text)
        task = json.loads(text)
        task = task.get("result", task)["id"]
        error, text = await call(client, "workitem", action="list", project_id=PROJECTS[OPEN])
        check("lists tasks", not error and "Test task" in text and f"Kept in {OPEN}" in text, text)
        error, text = await call(client, "workitem", action="delete", project_id=PROJECTS[OPEN], workitem_id=task)
        check("deletes own task", not error, text)
        error, text = await call(client, "workitem", action="list", project_id=PROJECTS[OPEN])
        check("only that task is gone", "Test task" not in text and f"Kept in {OPEN}" in text, text)
        error, text = await call(client, "workitem", action="list", project_id=PROJECTS[ADMIN])
        check("no data from an admin project id", error and "403" in text and "Kept in" not in text, text)
        error, text = await call(client, "workitem", action="list", project_id="x", per_page="LEAKMARK")
        check("invalid argument is an error", error and "LEAKMARK" in text, text)

        await call(client, "workitem", action="LEAKMARK")
        await call(client, "workitem", action="list", LEAKMARK="LEAKMARK")
        await call(client, "LEAKMARK", action="list")

    async with connect("guest", OPEN) as client:
        error, text = await call(client, "workitem", action="create", project_id=PROJECTS[OPEN], name="Guest task")
        check("guest cannot create", error and "403" in text, text)

    async with connect("owner", ADMIN) as admin, connect("member", OPEN) as member:
        answers = await asyncio.gather(*(call(c, "project", action="list") for _ in range(20) for c in (admin, member)))
        mixed = [
            text
            for i, (error, text) in enumerate(answers)
            if error or (f"of {ADMIN}" in text) != (i % 2 == 0) or (f"of {OPEN}\"" in text) != (i % 2 == 1)
        ]
        check("parallel callers never mix", not mixed, mixed)


async def removed_while_cached():
    async with connect("removed", OPEN) as client:
        error, text = await call(client, "workitem", action="list", project_id=PROJECTS[OPEN])
        check("just-removed member gets no data", error and "403" in text and "Kept in" not in text, text)


def removed():
    code = status(auth(KEYS["removed"], OPEN))
    check("removed member refused once the cache expires", code == 401, code)


phase = sys.argv[2]
if phase == "removed":
    removed()
else:
    asyncio.run({"main": main, "cached": removed_while_cached}[phase]())
sys.exit(failures > 0)
