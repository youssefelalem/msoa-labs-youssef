"""Lab 9 - Q12 demonstration: the team Inventory service behind jwt_guard.

Inventory belongs to Amal, so its code is not changed: the scope is checked in front of it.
"""
from fastapi import HTTPException
from fastapi.responses import JSONResponse

import jwt_guard
from main import app


@app.middleware("http")
async def check_scope(request, call_next):
    if request.url.path.startswith("/api/inventory"):
        scope = "inventory:read" if request.method == "GET" else "inventory:update"
        try:
            claims = jwt_guard.current_claims(request.headers.get("authorization"))
            jwt_guard.require_scope(scope)(claims)
        except HTTPException as error:
            return JSONResponse({"message": error.detail}, error.status_code, error.headers)
    return await call_next(request)
