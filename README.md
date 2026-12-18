# mcp-gateway

Eigener MCP-Gateway für Claude Team. Ziel: Auth und Backend-Anbindung außerhalb von Claude,
weniger Tokens durch zweistufige Suche (Server → Tools) und Passthrough.

## Phase 0: Spielzeug-Server (`server.py`)

Beantwortet drei Fragen zu Claude Team, bevor die Architektur feststeht:

| Frage | Tool |
|---|---|
| Welche Capabilities meldet der Client? | `whoami` |
| Lädt der Client die Tool-Liste nach `tools/list_changed`? | `list_servers`, `select_server` |
| Unterstützt der Client Elicitation (Bestätigung im Chat)? | `risky_action` |

Ohne Auth, keine sensiblen Tools. Nur hinter der Coolify-Zufallsdomain betreiben.

### Deploy (Coolify)

- Build Pack: Docker Compose (`docker-compose.yml`) oder alternativ Dockerfile, Port 8000, Health-Check `/health`
- Compose: Domain im Coolify-UI dem Service `mcp-gateway` auf Port 8000 zuweisen
- Optional `ALLOWED_HOSTS=<domain>` (aktiviert Host/Origin-Prüfung)
- In Claude Team als Custom Connector: `https://<domain>/mcp`

### Lokal testen

```
pip install -r requirements.txt
python server.py &
python tests/smoke_test.py
```

### Hinweise

- MCP-SDK 2.x: `ctx.notify_tools_changed()` erreicht nur `subscriptions/listen`-Abonnenten.
  Für klassische Clients wird `ctx.session.send_tool_list_changed()` verwendet.
- Dynamische Tools sind hier global, nicht pro Session. Reicht für den Test, nicht für den Gateway.
