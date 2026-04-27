"""
Arovm Social - FastAPI Backend
Wraps lambda_handler.py so it runs as a long-lived server on EC2
instead of a Lambda function. Zero changes needed to lambda_handler.py.
"""

import json
import os
import sys
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# ── Load lambda_handler.py from same directory (app/) ────────────────────────
sys.path.insert(0, os.path.dirname(__file__))
from lambda_handler import lambda_handler

app = FastAPI(title="Arovm Social API", version="1.0.0")

# ── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


# ── Universal proxy: HTTP request → Lambda event → response ──────────────────
@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"])
async def proxy(full_path: str, request: Request):
    body_bytes = await request.body()

    event = {
        "httpMethod": request.method,
        "path": f"/{full_path}",
        "pathParameters": {"proxy": full_path} if full_path else None,
        "queryStringParameters": dict(request.query_params) or None,
        "headers": dict(request.headers),
        "body": body_bytes.decode("utf-8") if body_bytes else None,
        "isBase64Encoded": False,
        "requestContext": {
            "identity": {"sourceIp": request.client.host if request.client else "unknown"}
        },
    }

    result = lambda_handler(event, {})

    status_code = result.get("statusCode", 200)
    headers = result.get("headers", {})
    body = result.get("body", "")

    try:
        parsed_body = json.loads(body) if isinstance(body, str) else body
        return JSONResponse(content=parsed_body, status_code=status_code, headers=headers)
    except (json.JSONDecodeError, TypeError):
        return Response(content=body, status_code=status_code, headers=headers)


# ── Health check ─────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok", "service": "arovm-social"}
