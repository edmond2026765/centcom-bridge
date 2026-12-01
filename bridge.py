from fastapi import FastAPI, Depends, HTTPException, Header
from pydantic import BaseModel
import uvicorn
import os
from semantica.semantic_extract import NamedEntityRecognizer, RelationExtractor
from semantica.context import ContextGraph

# Docs disabled: no public API surface leakage
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

SEMANTICA_API_KEY = os.environ.get("SEMANTICA_API_KEY", "centcom-super-secret-2026")


def verify_api_key(
    x_api_key: str = Header(None),
    authorization: str = Header(None),
):
    if x_api_key == SEMANTICA_API_KEY:
        return x_api_key
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "")
        if token == SEMANTICA_API_KEY:
            return token
    raise HTTPException(status_code=401, detail="Unauthorized: Invalid API Key")


GRAPH_FILE = "semantica_graph.json"

if os.path.exists(GRAPH_FILE):
    print(f"Loading existing graph from {GRAPH_FILE}")
    graph = ContextGraph.load_from_file(GRAPH_FILE)
else:
    print("Starting new graph in memory")
    graph = ContextGraph(advanced_analytics=True)

ner = NamedEntityRecognizer(confidence_threshold=0.5)
rel_ext = RelationExtractor(confidence_threshold=0.5)


class ExtractRequest(BaseModel):
    text: str


class DecisionRequest(BaseModel):
    category: str
    scenario: str
    reasoning: str
    outcome: str
    confidence: float


@app.get("/health")
async def health():
    return {"status": "ok", "service": "centcom-bridge", "build": "app.py-v2"}


@app.post("/api/enrich/extract", dependencies=[Depends(verify_api_key)])
async def extract_text(request: ExtractRequest):
    try:
        entities = ner.extract_entities(request.text)
        relations = rel_ext.extract_relations(request.text, entities=entities)
        return {
            "text": request.text,
            "entities": [str(e) for e in entities],
            "relations": [str(r) for r in relations],
        }
    except Exception as e:
        return {"error": str(e), "text": request.text}


@app.post("/api/record_decision", dependencies=[Depends(verify_api_key)])
async def record_decision(request: DecisionRequest):
    try:
        decision_id = graph.record_decision(
            category=request.category,
            scenario=request.scenario,
            reasoning=request.reasoning,
            outcome=request.outcome,
            confidence=request.confidence,
        )
        graph.save_to_file(GRAPH_FILE)
        return {"status": "success", "decision_id": decision_id, "saved_to_disk": True}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/graph/insights", dependencies=[Depends(verify_api_key)])
async def get_insights():
    try:
        return graph.get_decision_insights()
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))