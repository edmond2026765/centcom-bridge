# centcom-bridge

Semantica graph service for the CENTCOM pipeline (n8n workflow `CLMrOA9iufqx41FE`).

## Endpoints

| Method | Path | Contract |
|---|---|---|
| GET | `/health` | liveness + capability report (`semantica: true|false`, `decisions_stored`) |
| POST | `/api/enrich/extract` | `{text}` → `{text, entities, relations}` |
| POST | `/api/record_decision` | `{category, scenario, reasoning, outcome, confidence, session_id?, job_id?}` → `{decision_id, saved_to_disk}` |
| GET | `/api/graph/insights` | decision graph analytics |

`/docs`, `/redoc`, `/openapi.json` are intentionally disabled — the API surface is not exposed.

## Auth

Set `SEMANTICA_API_KEY` in the environment; every request must then carry a matching `x-api-key` header (n8n's Header Auth credential does exactly this). If unset, the service runs open — use only for bootstrap.

Use the **same value** as the n8n credential `Header Auth account 5` (`x-api-key`).

## Deploy on Railway

1. Create a Railway service from this repo (Dockerfile-less; Nixpacks auto-detects Python).
2. Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT` (or the `Procfile`).
3. Env: `SEMANTICA_API_KEY=<same as n8n header credential>`.
4. Optional graph engine: switch requirements to `requirements-graph.txt` contents once the base build is green. Base build deliberately excludes `semantica` so a native-dep failure can never block the service.

## Notes

- Decisions persist to `./data/decisions.json` (ephemeral on Railway — wire Supabase/Qdrant persistence next).
- `session_id`/`job_id` are first-class now: decision provenance survives to the graph.
