"""CENTCOM bridge — Semantica graph service for the CENTCOM pipeline.

Endpoints (contract used by n8n workflow CLMrOA9iufqx41FE):
  GET  /health                    — liveness + capability report
  POST /api/enrich/extract        — {text} -> {text, entities, relations}
  POST /api/record_decision       — DecisionRequest -> {decision_id, saved_to_disk}
  GET  /api/graph/insights        — decision graph analytics

Auth: if SEMANTICA_API_KEY is set in the environment, requests must send
matching `x-api-key` header (the n8n credentials send exactly that header).

The `semantica` package is OPTIONAL: the service runs and serves every
endpoint without it (semantica: false in /health), and upgrades itself
automatically if the package is installed (see requirements-graph.txt).
"""

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

APP_VERSION = "0.2.0"
DATA_DIR = Path(os.environ.get("CENTCOM_DATA_DIR", "./data"))
DECISIONS_FILE = DATA_DIR / "decisions.json"

try:  # optional dependency — never fatal
    from semantica.context import ContextGraph  # type: ignore

    _graph = ContextGraph(advanced_analytics=True)
    SEMANTICA_AVAILABLE = True
    SEMANTICA_ERROR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _graph = None
    SEMANTICA_AVAILABLE = False
    SEMANTICA_ERROR = str(exc)

# docs/openapi deliberately disabled: the API surface is not public.
app = FastAPI(title="CENTCOM Bridge", version=APP_VERSION, docs_url=None, redoc_url=None, openapi_url=None)

API_KEY = os.environ.get("SEMANTICA_API_KEY", "").strip()


def require_key(x_api_key: Optional[str]) -> None:
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="invalid api key")


class ExtractRequest(BaseModel):
    text: str


class DecisionRequest(BaseModel):
    category: str
    scenario: str
    reasoning: str
    outcome: str
    confidence: float
    session_id: Optional[str] = None
    job_id: Optional[str] = None


def _load_decisions() -> List[Dict[str, Any]]:
    if DECISIONS_FILE.exists():
        try:
            return json.loads(DECISIONS_FILE.read_text())
        except Exception:  # noqa: BLE001
            return []
    return []


def _save_decisions(rows: List[Dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DECISIONS_FILE.write_text(json.dumps(rows, indent=2))


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "centcom-bridge",
        "version": APP_VERSION,
        "semantica": SEMANTICA_AVAILABLE,
        "semantica_error": SEMANTICA_ERROR,
        "decisions_stored": len(_load_decisions()),
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/enrich/extract")
def extract(req: ExtractRequest, x_api_key: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    require_key(x_api_key)
    text = (req.text or "").strip()
    if not text:
        return {"text": "", "entities": [], "relations": [], "extractor": "empty"}
    result: Dict[str, Any] = {"text": text, "entities": [], "relations": [], "extractor": "fallback"}
    if SEMANTICA_AVAILABLE:
        try:  # best-effort; semantica extraction API varies by version
            from semantica.extract import extract_entities  # type: ignore

            entities = extract_entities(text) or []
            result["entities"] = entities
            result["extractor"] = "semantica"
        except Exception:  # noqa: BLE001
            pass
    return result


@app.post("/api/record_decision")
def record_decision(req: DecisionRequest, x_api_key: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    require_key(x_api_key)
    decision_id: Optional[str] = None
    if SEMANTICA_AVAILABLE and _graph is not None:
        try:
            decision_id = _graph.record_decision(
                category=req.category,
                scenario=req.scenario,
                reasoning=req.reasoning,
                outcome=req.outcome,
                confidence=req.confidence,
            )
        except Exception:  # noqa: BLE001
            decision_id = None
    row = req.model_dump()
    row.update(
        {
            "decision_id": decision_id or str(uuid.uuid4()),
            "session_id": req.session_id,
            "job_id": req.job_id,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    rows = _load_decisions()
    rows.append(row)
    _save_decisions(rows)
    return {"decision_id": row["decision_id"], "saved_to_disk": True, "semantica": SEMANTICA_AVAILABLE}


@app.get("/api/graph/insights")
def insights(x_api_key: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    require_key(x_api_key)
    rows = _load_decisions()
    by_category: Dict[str, int] = {}
    by_outcome: Dict[str, int] = {}
    confidences: List[float] = []
    for row in rows:
        cat = row.get("category", "unknown")
        out = row.get("outcome", "unknown")
        by_category[cat] = by_category.get(cat, 0) + 1
        by_outcome[out] = by_outcome.get(out, 0) + 1
        conf = row.get("confidence")
        if isinstance(conf, (int, float)):
            confidences.append(float(conf))
    recent = sorted(rows, key=lambda r: r.get("recorded_at", ""))[-5:]
    return {
        "total_decisions": len(rows),
        "by_category": by_category,
        "by_outcome": by_outcome,
        "avg_confidence": (sum(confidences) / len(confidences)) if confidences else None,
        "recent": [
            {k: r.get(k) for k in ("decision_id", "category", "scenario", "outcome", "confidence", "session_id", "recorded_at")}
            for r in recent
        ],
        "semantica": SEMANTICA_AVAILABLE,
    }
