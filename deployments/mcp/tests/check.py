# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import asyncio, json, sys, httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
d=json.loads(sys.argv[1]); phase=sys.argv[2]; K=d["keys"]; P=d["pid"]; URL="http://mcptest-mcp:8211/mcp"
bad=0
def ok(name, cond, info=""):
    global bad; bad+=not cond; print("PASS" if cond else "FAIL", name, info)
def raw(h):
    return httpx.post(URL, headers={"Accept":"application/json, text/event-stream",**h}, json={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}).status_code
def H(k,s): return {"Authorization":"Bearer "+k,"X-Workspace-Slug":s}
def client(k,s): return Client(StreamableHttpTransport(URL, headers=H(k,s)))
async def call(c,t,**a):
    r=await c.call_tool(t,a,raise_on_error=False); return r.is_error, " ".join(getattr(x,"text","") for x in r.content)
async def main():
    if phase=="removed":
        c=raw(H(K["removed"],"dronolab")); ok("removed member refused after cache expiry", c==401, c); return
    if phase=="cached":
        async with client(K["removed"],"dronolab") as c:
            e,t=await call(c,"workitem",action="list",project_id=P["dronolab"]); ok("just-removed member gets no data while cached", "secret" not in t and "Test task" not in t, t[:130])
        return
    for n,h in {"no key":{"X-Workspace-Slug":"dronolab"},"fake key":H("plane_api_fake","dronolab"),"no workspace":{"Authorization":"Bearer "+K["owner"]},"path trick":H(K["member"],"dronolab/../dronolab-admin"),"unknown workspace":H(K["owner"],"nope"),"unaccepted account":H(K["unaccepted"],"dronolab"),"unaccepted -> admin":H(K["unaccepted"],"dronolab-admin"),"member -> admin workspace":H(K["member"],"dronolab-admin"),"guest -> admin workspace":H(K["guest"],"dronolab-admin")}.items():
        c=raw(h); ok("refused: "+n, c==401, c)
    for n,s in (("owner","dronolab"),("owner","dronolab-admin"),("member","dronolab"),("guest","dronolab"),("removed","dronolab")):
        c=raw(H(K[n],s)); ok(f"accepted: {n} -> {s}", c==200, c)
    async with client(K["member"],"dronolab") as c:
        tools=await c.list_tools(); print("tools:",len(tools), [t.name for t in tools])
        e,t=await call(c,"project",action="list"); ok("list projects, own workspace only", not e and "P dronolab" in t and "P dronolab-admin" not in t, t[:90])
        e,t=await call(c,"workitem",action="create",project_id=P["dronolab"],name="Test task"); ok("create task", not e and "Test task" in t, t[:200])
        try: i=json.loads(t); i=i.get("id")
        except Exception: i=None
        e,t=await call(c,"workitem",action="list",project_id=P["dronolab"]); ok("list tasks", "Test task" in t, t[:100])
        e,t=await call(c,"workitem",action="list",project_id=P["dronolab-admin"]); ok("admin project id gives no data", "P dronolab-admin" not in t and (e or "rror" in t or "403" in t), t[:130])
        if i:
            e,t=await call(c,"workitem",action="delete",project_id=P["dronolab"],workitem_id=i); print("delete by creator:",e,t[:150])
            e,t=await call(c,"workitem",action="list",project_id=P["dronolab"]); ok("task gone after delete","Test task" not in t,t[:100])
    async with client(K["guest"],"dronolab") as c:
        e,t=await call(c,"workitem",action="create",project_id=P["dronolab"],name="Guest task"); ok("guest cannot create", e or "403" in t or "rror" in t, t[:130])
asyncio.run(main()); 
sys.exit(bad>0)
