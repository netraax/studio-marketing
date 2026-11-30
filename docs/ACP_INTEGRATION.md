# Intégration ACP — Marketing Studio

## Architecture

```
Dashboard React → FastAPI (app.py) → devin_bridge.py (MissionManager)
    → acp.py (AcpConnection) → processus `devin acp --process-model in-process`
```

- `dashboard/backend/acp.py` : client ACP Python pur — ndjson JSON-RPC sur stdio.
  Testé réellement contre devin.exe v3000.15.14.
- `dashboard/backend/devin_bridge.py` : gestionnaire de missions — 10 types,
  chacun construit sur les skills/moteur réels du projet. Persistance SQLite (devin_runs).
- Permissions humaines : session/request_permission forwardée au dashboard,
  réponse renvoyée à l'agent. Approbation ≠ autorisation de publication externe.

## Chemins critiques

- CLI : `%LOCALAPPDATA%\Programs\Devin\resources\app\extensions\windsurf\devin\bin\devin.exe`
- Handshake : initialize → protocolVersion 1, clientCapabilities minimales (pas de fs/terminal —
  l'agent utilise ses propres outils)
- Modes : plan (lecture seule), ask, accept-edits, smart — bypass INTERDIT par l'API

## Reutilisation du studio UE

Patterns repris de apps/agent/src/devin/session.ts (netraax/test-gpt, feature/devin-acp-integration) :
spawn in-process, ndjson, permissions forwardées, modes de session, usage tracking.
Réécriture Python — aucun code TS copiable (couplage daemon ue-mcp).
