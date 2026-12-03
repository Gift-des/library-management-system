"""Explicit Flask routes for the Library API gateway.

The OpenAPI file is documentation and the contract. These route definitions
are deliberately written directly in Flask so the gateway is easy to explain
and debug. Feature teams provide the implementations through interface.py.
"""

from __future__ import annotations

from typing import Any

from flask import Blueprint, current_app, jsonify, request

from .interface import (
    APIError,
    invoke_feature,
    normalize_pagination,
    register_error_handlers,
)


gateway_blueprint = Blueprint("api_gateway", __name__)


def _json_body(required_fields: tuple[str, ...] = ()) -> dict[str, Any]:
    body = request.get_json(silent=True)
    if body is None:
        body = {}
    if not isinstance(body, dict):
        raise APIError("BAD_REQUEST", "The request body must be a JSON object", 400)
    for field in required_fields:
        if field not in body:
            raise APIError("BAD_REQUEST", f"Missing required body field: {field}", 400)
    return body


def _pagination() -> dict[str, int]:
    page, limit, offset = normalize_pagination(
        request.args.get("page"),
        request.args.get("limit"),
    )
    return {"page": page, "limit": limit, "offset": offset}


def _query_payload() -> dict[str, Any]:
    payload = dict(request.args)
    payload["_pagination"] = _pagination()
    return payload


def _require_auth(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer ") or not authorization[7:].strip():
        raise APIError("UNAUTHORIZED", "Missing or invalid bearer token", 401)

    providers = current_app.extensions.get("lbms_feature_providers", {})
    validator = providers.get("auth.validate_bearer_token")
    if callable(validator):
        identity = validator(authorization[7:].strip())
        if identity is not None:
            payload["_identity"] = identity
    return payload


def _dispatch(operation_id: str, payload: dict[str, Any], status: int = 200):
    result = invoke_feature(operation_id, payload)
    if isinstance(result, tuple) and len(result) == 2:
        body, result_status = result
        if isinstance(result_status, int):
            if result_status == 204:
                return "", 204
            return jsonify(body), result_status
    if status == 204:
        return "", 204
    return jsonify(result), status


# System

@gateway_blueprint.get("/health")
def checkHealth():
    database_health = current_app.extensions.get("database_health")
    database_status = (
        database_health().get("status", "disconnected")
        if callable(database_health)
        else "unavailable"
    )
    status = 200 if database_status == "connected" else 503
    return jsonify(
        status="ok" if status == 200 else "degraded",
        database=database_status,
    ), status


# Authentication

@gateway_blueprint.post("/auth/login")
def login():
    return _dispatch("login", _json_body(("email", "password")), 200)


# Books

@gateway_blueprint.get("/books")
def listBooks():
    payload = _require_auth(_query_payload())
    return _dispatch("listBooks", payload, 200)


@gateway_blueprint.post("/books")
def createBook():
    payload = _require_auth(_json_body(("title",)))
    return _dispatch("createBook", payload, 201)


@gateway_blueprint.get("/books/<int:bookId>")
def getBook(bookId):
    payload = _require_auth({"bookId": bookId})
    return _dispatch("getBook", payload, 200)


@gateway_blueprint.put("/books/<int:bookId>")
def replaceBook(bookId):
    payload = _require_auth({"bookId": bookId, **_json_body(("title",))})
    return _dispatch("replaceBook", payload, 200)


@gateway_blueprint.patch("/books/<int:bookId>")
def updateBook(bookId):
    payload = _require_auth({"bookId": bookId, **_json_body()})
    return _dispatch("updateBook", payload, 200)


@gateway_blueprint.delete("/books/<int:bookId>")
def deleteBook(bookId):
    payload = _require_auth({"bookId": bookId})
    return _dispatch("deleteBook", payload, 204)


# Members

@gateway_blueprint.get("/members")
def listMembers():
    payload = _require_auth(_query_payload())
    return _dispatch("listMembers", payload, 200)


@gateway_blueprint.post("/members")
def registerMember():
    return _dispatch("registerMember", _json_body(("name", "email", "memberType")), 201)


@gateway_blueprint.get("/members/<int:memberId>")
def getMember(memberId):
    payload = _require_auth({"memberId": memberId})
    return _dispatch("getMember", payload, 200)


@gateway_blueprint.patch("/members/<int:memberId>")
def updateMember(memberId):
    payload = _require_auth({"memberId": memberId, **_json_body()})
    return _dispatch("updateMember", payload, 200)


@gateway_blueprint.post("/members/<int:memberId>/deactivate")
def deactivateMember(memberId):
    payload = _require_auth({"memberId": memberId})
    return _dispatch("deactivateMember", payload, 200)


# Loans

@gateway_blueprint.get("/loans")
def listLoans():
    payload = _require_auth(_query_payload())
    return _dispatch("listLoans", payload, 200)


@gateway_blueprint.post("/loans")
def borrowBook():
    payload = _require_auth(_json_body(("bookId", "memberId")))
    return _dispatch("borrowBook", payload, 201)


@gateway_blueprint.get("/loans/<int:loanId>")
def getLoan(loanId):
    payload = _require_auth({"loanId": loanId})
    return _dispatch("getLoan", payload, 200)


@gateway_blueprint.post("/loans/<int:loanId>/return")
def returnLoan(loanId):
    payload = _require_auth({"loanId": loanId, **_json_body()})
    return _dispatch("returnLoan", payload, 200)


@gateway_blueprint.post("/loans/<int:loanId>/renew")
def renewLoan(loanId):
    payload = _require_auth({"loanId": loanId})
    return _dispatch("renewLoan", payload, 200)


# Reservations

@gateway_blueprint.get("/reservations")
def listReservations():
    payload = _require_auth(_query_payload())
    return _dispatch("listReservations", payload, 200)


@gateway_blueprint.post("/reservations")
def createReservation():
    payload = _require_auth(_json_body(("bookId", "memberId")))
    return _dispatch("createReservation", payload, 201)


@gateway_blueprint.get("/reservations/<int:reservationId>")
def getReservation(reservationId):
    payload = _require_auth({"reservationId": reservationId})
    return _dispatch("getReservation", payload, 200)


@gateway_blueprint.delete("/reservations/<int:reservationId>")
def cancelReservation(reservationId):
    payload = _require_auth({"reservationId": reservationId})
    return _dispatch("cancelReservation", payload, 204)


# Fines

@gateway_blueprint.get("/fines")
def listFines():
    payload = _require_auth(_query_payload())
    return _dispatch("listFines", payload, 200)


@gateway_blueprint.get("/fines/<int:fineId>")
def getFine(fineId):
    payload = _require_auth({"fineId": fineId})
    return _dispatch("getFine", payload, 200)


@gateway_blueprint.post("/fines/calculate")
def calculateFine():
    payload = _require_auth(_json_body(("loanId",)))
    return _dispatch("calculateFine", payload, 200)


@gateway_blueprint.post("/fines/<int:fineId>/pay")
def payFine(fineId):
    payload = _require_auth({"fineId": fineId, **_json_body(("phone",))})
    return _dispatch("payFine", payload, 200)


# Categories

@gateway_blueprint.get("/categories")
def listCategories():
    return _dispatch("listCategories", _query_payload(), 200)


@gateway_blueprint.post("/categories")
def createCategory():
    payload = _require_auth(_json_body(("name",)))
    return _dispatch("createCategory", payload, 201)


@gateway_blueprint.get("/categories/<int:categoryId>")
def getCategory(categoryId):
    return _dispatch("getCategory", {"categoryId": categoryId}, 200)


# Authors

@gateway_blueprint.get("/authors")
def listAuthors():
    return _dispatch("listAuthors", _query_payload(), 200)


@gateway_blueprint.post("/authors")
def createAuthor():
    payload = _require_auth(_json_body(("name",)))
    return _dispatch("createAuthor", payload, 201)


@gateway_blueprint.get("/authors/<int:authorId>")
def getAuthor(authorId):
    return _dispatch("getAuthor", {"authorId": authorId}, 200)


# Notifications

@gateway_blueprint.get("/notifications")
def listNotifications():
    payload = _require_auth(_query_payload())
    return _dispatch("listNotifications", payload, 200)


@gateway_blueprint.post("/notifications")
def sendNotification():
    payload = _require_auth(_json_body(("memberId", "channel", "subject", "body")))
    return _dispatch("sendNotification", payload, 201)


@gateway_blueprint.post("/notifications/email")
def sendEmailNotification():
    payload = _require_auth(_json_body(("memberId", "subject", "body")))
    return _dispatch("sendEmailNotification", payload, 202)


@gateway_blueprint.post("/notifications/sms")
def sendSmsNotification():
    payload = _require_auth(_json_body(("memberId", "message")))
    return _dispatch("sendSmsNotification", payload, 202)


# External integrations

@gateway_blueprint.get("/external/isbn/<isbn>")
def lookupBookByIsbn(isbn):
    payload = _require_auth({"isbn": isbn})
    return _dispatch("lookupBookByIsbn", payload, 200)


@gateway_blueprint.get("/external/students/verify")
def verifyStudentEnrollment():
    reg_no = request.args.get("regNo")
    if not reg_no:
        raise APIError("BAD_REQUEST", "Missing required query parameter: regNo", 400)
    return _dispatch("verifyStudentEnrollment", {"regNo": reg_no}, 200)


# Payments

@gateway_blueprint.post("/payments/mpesa/initiate")
def initiateMpesaPayment():
    payload = _require_auth(_json_body(("fineId", "phone")))
    return _dispatch("initiateMpesaPayment", payload, 202)


# AI

@gateway_blueprint.get("/ai/recommendations/<int:memberId>")
def getBookRecommendations(memberId):
    payload = _require_auth({"memberId": memberId})
    return _dispatch("getBookRecommendations", payload, 200)


@gateway_blueprint.get("/ai/search")
def searchBooks():
    q = request.args.get("q")
    if not q:
        raise APIError("BAD_REQUEST", "Missing required query parameter: q", 400)
    payload = _require_auth({"q": q})
    return _dispatch("searchBooks", payload, 200)


@gateway_blueprint.get("/ai/forecast/demand")
def forecastBookDemand():
    payload = _require_auth(dict(request.args))
    horizon = payload.get("horizonDays")
    if horizon is not None:
        try:
            horizon = int(horizon)
        except (TypeError, ValueError):
            raise APIError("BAD_REQUEST", "horizonDays must be an integer", 400)
        if horizon < 1 or horizon > 365:
            raise APIError("BAD_REQUEST", "horizonDays must be between 1 and 365", 400)
        payload["horizonDays"] = horizon
    category_id = payload.get("categoryId")
    if category_id is not None:
        try:
            payload["categoryId"] = int(category_id)
        except (TypeError, ValueError):
            raise APIError("BAD_REQUEST", "categoryId must be an integer", 400)
    return _dispatch("forecastBookDemand", payload, 200)


@gateway_blueprint.post("/ai/categorize")
def suggestBookCategories():
    payload = _require_auth(_json_body(("title",)))
    return _dispatch("suggestBookCategories", payload, 200)


@gateway_blueprint.post("/ai/chat")
def chatWithLibraryAssistant():
    payload = _require_auth(_json_body(("message",)))
    return _dispatch("chatWithLibraryAssistant", payload, 200)


def initialize_gateway(app) -> dict:
    """Register explicit gateway routes and the shared error handlers."""

    register_error_handlers(app)
    app.register_blueprint(gateway_blueprint)

    for rule in list(app.url_map.iter_rules()):
        if not rule.endpoint.startswith("api_gateway.") or rule.rule == "/static/<path:filename>":
            continue
        view = app.view_functions[rule.endpoint]
        methods = [method for method in rule.methods if method not in {"HEAD", "OPTIONS"}]
        app.add_url_rule(
            "/v1" + rule.rule,
            endpoint="v1_" + rule.endpoint.split(".", 1)[1],
            view_func=view,
            methods=methods,
        )

    app.extensions["openapi_operation_count"] = sum(
        1
        for rule in app.url_map.iter_rules()
        if rule.endpoint.startswith(("api_gateway.", "v1_"))
        and rule.rule not in {"/static/<path:filename>"}
    ) // 2
    return {}
