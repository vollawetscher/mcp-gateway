"""MCP-Gateway Spielzeug-Server (Phase 0).

Zweck: drei Fragen beantworten, bevor die Architektur festgenagelt wird.
  1. Welche Capabilities meldet Claude Team beim Connect?      -> Tool `whoami`
  2. Lädt Claude Team die Tool-Liste nach `tools/list_changed`? -> Tools `select_server`
  3. Unterstützt Claude Team Elicitation (Bestätigung im Chat)?  -> Tool `risky_action`

Bewusst ohne Auth und ohne sensible Tools. Nur für den Test hinter der
schwer erratbaren Coolify-Domain betreiben.
"""

from __future__ import annotations

import json
import logging
import os

import uvicorn
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings

log = logging.getLogger("mcp-gateway")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

mcp = MCPServer(
    "mcp-gateway-toy",
    instructions=(
        "Test-Server. Rufe `whoami` auf, dann `list_servers` und `select_server`, "
        "danach `risky_action`. Beobachte, ob nach `select_server` neue Tools erscheinen."
    ),
)

# --- Dynamische Tool-Gruppen (global, nicht pro Session: reicht für den Test) ---

SERVERS = {
    "alpha": ["alpha_hello", "alpha_time"],
    "beta": ["beta_hello", "beta_echo"],
}
_active: list[str] = []


def _make_tools(server: str):
    """Erzeugt die Tool-Funktionen einer simulierten Backend-Gruppe."""
    import datetime as dt

    def hello() -> str:
        return f"Hallo aus Backend '{server}'."

    def second() -> str:
        if server == "alpha":
            return dt.datetime.now(dt.timezone.utc).isoformat()
        return f"echo von {server}"

    names = SERVERS[server]
    return {names[0]: hello, names[1]: second}


# --- Tools ---------------------------------------------------------------------


def _client_info(ctx: Context) -> dict:
    caps = ctx.client_capabilities
    return {
        "protocol_version": str(ctx.protocol_version),
        "client_capabilities": caps.model_dump(exclude_none=True) if caps else None,
        "user_agent": (ctx.headers or {}).get("user-agent") if hasattr(ctx, "headers") else None,
    }


@mcp.tool()
def whoami(ctx: Context) -> str:
    """Zeigt, was der Client beim Connect an Capabilities gemeldet hat."""
    info = _client_info(ctx)
    log.info("whoami: %s", json.dumps(info))
    return json.dumps(info, indent=2)


@mcp.tool()
def list_servers() -> str:
    """Listet die simulierten Backend-Server (Stufe 1 der zweistufigen Suche)."""
    return json.dumps({k: {"tools": v} for k, v in SERVERS.items()}, indent=2)


@mcp.tool()
async def select_server(name: str, ctx: Context) -> str:
    """Wählt einen Backend-Server: seine Tools werden dynamisch eingeblendet
    und `tools/list_changed` wird gesendet (Stufe 2, Passthrough)."""
    if name not in SERVERS:
        return f"Unbekannt: {name}. Gültig: {', '.join(SERVERS)}"
    for old in _active:
        mcp.remove_tool(old)
    _active.clear()
    for tool_name, fn in _make_tools(name).items():
        mcp.add_tool(fn, name=tool_name, description=f"Simuliertes Tool von '{name}'.")
        _active.append(tool_name)
    # SDK 2.x: ctx.notify_tools_changed() geht nur an `subscriptions/listen`-Abonnenten.
    # Claude Team spricht (Stand Protokoll 2025-11-25) die klassische Session-Notification.
    await ctx.session.send_tool_list_changed()
    log.info("select_server: %s -> %s, list_changed gesendet", name, _active)
    return (
        f"'{name}' aktiv. Neue Tools: {', '.join(_active)}. "
        "Falls du sie nicht siehst, hat der Client list_changed ignoriert."
    )


class Confirm(BaseModel):
    approve: bool = Field(description="Aktion wirklich ausführen?")


@mcp.tool()
async def risky_action(target: str, ctx: Context) -> str:
    """Simuliert eine riskante Aktion und fragt per Elicitation um Bestätigung."""
    caps = ctx.client_capabilities
    supports = bool(caps and caps.elicitation)
    log.info("risky_action target=%s elicitation_supported=%s", target, supports)
    if not supports:
        return "ELICITATION_NICHT_UNTERSTUETZT: Client hat keine elicitation-Capability gemeldet."
    try:
        result = await ctx.elicit(f"Aktion auf '{target}' wirklich ausführen?", Confirm)
    except Exception as exc:  # Client meldet Capability, scheitert aber
        log.exception("elicit fehlgeschlagen")
        return f"ELICITATION_FEHLER: {type(exc).__name__}: {exc}"
    if result.action == "accept" and result.data and result.data.approve:
        return f"Ausgeführt (simuliert): {target}"
    return f"Abgebrochen (action={result.action})."


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


# --- Start ---------------------------------------------------------------------


def build_app():
    hosts = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()]
    security = (
        TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=hosts,
            allowed_origins=[f"https://{h}" for h in hosts],
        )
        if hosts
        else None
    )
    # Stateful (Standard): list_changed braucht eine offene Session mit SSE-Stream.
    return mcp.streamable_http_app(host="0.0.0.0", transport_security=security)


app = build_app()

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
