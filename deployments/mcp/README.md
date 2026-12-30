# Shared Plane MCP server

Lets club members manage Plane from an AI app (Claude Code, for example) with their
own Plane API key. It runs [`plane-mcp-server`](https://pypi.org/project/plane-mcp-server/)
in its own container next to the Plane stack.

## Who gets in

Each request carries a personal API key and names a workspace. `app.py` asks Plane's
API whether the key's owner is an active member of that workspace and refuses the
request otherwise, so an account that no admin has accepted cannot use it. An
accepted key is remembered for up to 60 seconds to save the member's API rate limit;
Plane still applies the member's own permissions to every action.

The server holds no API key of its own, and does not log request contents. Plane itself
records API key requests in its database, whichever tool makes them.

Attachments are not available: the package's attachment tool can fetch any URL a caller
gives it. Tools for paid Plane features are left out too.

## Connect (members)

1. In Plane: Profile settings > API tokens > create one, **with an expiry date**.
   Treat it like a password.
2. Add the server, once per workspace. The address ends with the workspace:

   - `https://dronolab-admin.tail1fe55b.ts.net/mcp/dronolab`
   - `https://dronolab-admin.tail1fe55b.ts.net/mcp/dronolab-admin`

**Claude app** (add it on the web or desktop): Settings > Connectors > Add > custom
connector. Paste the address, choose no sign-in, and under Request headers add
`authorization` with the value `Bearer <your key>`. Only do this on a personal Claude
plan: on Team and Enterprise the key is shared, so everyone would act as you.

**Claude Code**:

```sh
claude mcp add --scope user --transport http dronolab-plane \
  https://dronolab-admin.tail1fe55b.ts.net/mcp/dronolab --header "Authorization: Bearer <your key>"
```

Claude Code stores the key in `~/.claude.json`, and the command stays in your shell history.

Plain `/mcp` with an `X-Workspace-Slug` header also works. The app must be able to send an
`Authorization` header; apps that only offer an OAuth sign-in will not work.

Plane's default limit is 60 API requests a minute per key.

## Run (server)

```sh
docker compose up -d --build          # joins the plane_default network, listens on 127.0.0.1:8211
tailscale funnel --bg --set-path=/mcp http://127.0.0.1:8211/mcp
```

Take it offline: `tailscale funnel --set-path=/mcp off`, then `docker compose down`.

## Test

Build the images first (`docker compose build` here, and the Plane stack's `plane-api`).
`bash tests/run.sh` starts a throwaway Plane with fake users and checks who is let in.

To upgrade, install the new `plane-mcp-server` in a clean Python 3.13 container, replace
`requirements.txt` with its `pip freeze`, rebuild and run the tests.
