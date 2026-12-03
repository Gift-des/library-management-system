"""Public API gateway contracts.

Provided by API Gateway:
- normalize_pagination
- parse_sort
- APIError
- register_error_handlers
- get_openapi_contract
- register_feature_provider
- invoke_feature
- register_contract_routes

Consumed from feature interfaces:
- auth.validate_bearer_token
- core_library.<operation function>
- database.check_database_health
- payments.initiate_mpesa_payment
- external.<operation function>
- ai.<operation function>
- notifications.<operation function>
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from flask import Flask, jsonify, request

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML is declared in requirements.txt
    yaml = None


@dataclass(frozen=True)
class APIError(Exception):
    """A normalized error returned by every API route."""

    code: str
    message: str
    status: int = 400


def normalize_pagination(
    page: Any = None,
    limit: Any = None,
) -> tuple[int, int, int]:
    """Validate the contract's page and limit values.

    Missing values default to page 1 and limit 20. The returned tuple is
    ``(page, limit, offset)`` for use by a list feature.
    """

    try:
        page_value = int(page if page is not None else 1)
        limit_value = int(limit if limit is not None else 20)
    except (TypeError, ValueError):
        raise APIError("BAD_REQUEST", "page and limit must be integers", 400)

    if page_value < 1:
        raise APIError("BAD_REQUEST", "page must be at least 1", 400)
    if limit_value < 1 or limit_value > 100:
        raise APIError("BAD_REQUEST", "limit must be between 1 and 100", 400)

    return page_value, limit_value, (page_value - 1) * limit_value


def parse_sort(sort: str | None, allowed_fields: Iterable[str]) -> str | None:
    """Validate a sort expression against feature-approved fields.

    A leading ``-`` means descending order. Returns the validated expression,
    or ``None`` when no sort was requested. Invalid fields raise APIError.
    """

    if not sort:
        return None

    descending = sort.startswith("-")
    field = sort[1:] if descending else sort
    if field not in set(allowed_fields):
        raise APIError("BAD_REQUEST", f"Invalid sort field: {field}", 400)
    return f"-{field}" if descending else field


def page_meta(page: int, limit: int, total: int) -> dict[str, int]:
    """Build the standard pagination metadata object for list responses."""
    return {"page": page, "limit": limit, "total": total}


def register_error_handlers(app: Flask) -> None:
    """Attach shared JSON handlers for gateway, routing, and server errors."""

    @app.errorhandler(APIError)
    def handle_api_error(error: APIError):
        """Return an APIError's code, message, and declared HTTP status."""
        return jsonify(code=error.code, message=error.message), error.status

    @app.errorhandler(404)
    def handle_not_found(_error):
        """Return the shared NOT_FOUND response for an unknown route."""
        return jsonify(code="NOT_FOUND", message=f"Route {request.path} was not found"), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        """Return the shared METHOD_NOT_ALLOWED response for a known route."""
        return jsonify(code="METHOD_NOT_ALLOWED", message="Method is not allowed for this route"), 405

    @app.errorhandler(400)
    def handle_bad_request(error):
        """Convert Flask's malformed-request error into the shared error shape."""
        message = getattr(error, "description", "The request is invalid")
        return jsonify(code="BAD_REQUEST", message=str(message)), 400

    @app.errorhandler(500)
    def handle_internal_error(_error):
        """Log an unhandled server exception and hide its details from clients."""
        app.logger.exception("Unhandled internal API error")
        return jsonify(code="INTERNAL_ERROR", message="An unexpected server error occurred"), 500


def get_openapi_contract(spec_path: str | Path) -> Mapping[str, Any]:
    """Load the canonical OpenAPI YAML and check its basic document structure."""

    path = Path(spec_path)
    if not path.is_file():
        raise RuntimeError(f"OpenAPI contract not found: {path}")
    if yaml is None:
        raise RuntimeError("PyYAML is required to load the OpenAPI contract")

    with path.open("r", encoding="utf-8") as contract_file:
        contract = yaml.safe_load(contract_file)

    if not isinstance(contract, dict):
        raise RuntimeError("OpenAPI contract must contain a YAML object")
    if not str(contract.get("openapi", "")).startswith("3."):
        raise RuntimeError("OpenAPI 3.x contract is required")
    if not isinstance(contract.get("paths"), dict):
        raise RuntimeError("OpenAPI contract has no paths section")

    return contract


FEATURE_OPERATION_PROVIDERS: dict[str, Callable[..., Any]] = {}

GATEWAY_PROVIDES = (
    "checkHealth", "login", "listBooks", "createBook", "getBook",
    "replaceBook", "updateBook", "deleteBook", "listMembers",
    "registerMember", "getMember", "updateMember", "deactivateMember",
    "listLoans", "borrowBook", "getLoan", "returnLoan", "renewLoan",
    "listReservations", "createReservation", "getReservation",
    "cancelReservation", "listFines", "getFine", "calculateFine",
    "payFine", "listCategories", "createCategory", "getCategory",
    "listAuthors", "createAuthor", "getAuthor", "listNotifications",
    "sendNotification", "lookupBookByIsbn", "verifyStudentEnrollment",
    "initiateMpesaPayment", "getBookRecommendations", "searchBooks",
    "sendEmailNotification", "sendSmsNotification",
    "forecastBookDemand", "suggestBookCategories",
    "chatWithLibraryAssistant",
)

GATEWAY_CONSUMES = {
    "auth": ("login", "auth.validate_bearer_token"),
    "core_library": (
        "listBooks", "createBook", "getBook", "replaceBook", "updateBook",
        "deleteBook", "listMembers", "registerMember", "getMember",
        "updateMember", "deactivateMember", "listLoans", "borrowBook",
        "getLoan", "returnLoan", "renewLoan", "listReservations",
        "createReservation", "getReservation", "cancelReservation",
        "listFines", "getFine", "calculateFine", "payFine",
        "listCategories", "createCategory", "getCategory", "listAuthors",
        "createAuthor", "getAuthor",
    ),
    "notifications": (
        "listNotifications", "sendNotification", "sendEmailNotification",
        "sendSmsNotification",
    ),
    "external_integrations": (
        "lookupBookByIsbn", "verifyStudentEnrollment",
    ),
    "payments": ("initiateMpesaPayment",),
    "ai_features": (
        "getBookRecommendations", "searchBooks", "forecastBookDemand",
        "suggestBookCategories", "chatWithLibraryAssistant",
    ),
    "database": ("checkDatabaseHealth",),
}

# Canonical operation ownership: gateway operations map to feature interfaces.
# A provider registers implementation(callable) using register_feature_provider.
CONTRACT_OPERATION_FEATURES = {
    "checkHealth": "database",
    "login": "auth",
    "listBooks": "core_library",
    "createBook": "core_library",
    "getBook": "core_library",
    "replaceBook": "core_library",
    "updateBook": "core_library",
    "deleteBook": "core_library",
    "listMembers": "core_library",
    "registerMember": "core_library",
    "getMember": "core_library",
    "updateMember": "core_library",
    "deactivateMember": "core_library",
    "listLoans": "core_library",
    "borrowBook": "core_library",
    "getLoan": "core_library",
    "returnLoan": "core_library",
    "renewLoan": "core_library",
    "listReservations": "core_library",
    "createReservation": "core_library",
    "getReservation": "core_library",
    "cancelReservation": "core_library",
    "listFines": "core_library",
    "getFine": "core_library",
    "calculateFine": "core_library",
    "payFine": "core_library",
    "listCategories": "core_library",
    "createCategory": "core_library",
    "getCategory": "core_library",
    "listAuthors": "core_library",
    "createAuthor": "core_library",
    "getAuthor": "core_library",
    "listNotifications": "notifications",
    "sendNotification": "notifications",
    "lookupBookByIsbn": "external_integrations",
    "verifyStudentEnrollment": "external_integrations",
    "initiateMpesaPayment": "payments",
    "getBookRecommendations": "ai_features",
    "searchBooks": "ai_features",
    "sendEmailNotification": "notifications",
    "sendSmsNotification": "notifications",
    "forecastBookDemand": "ai_features",
    "suggestBookCategories": "ai_features",
    "chatWithLibraryAssistant": "ai_features",
}


def register_feature_provider(operation_id: str, provider: Callable[..., Any]) -> None:
    """Register a feature implementation under its OpenAPI operationId.

    Feature modules call this during application setup. The provider receives
    the gateway's normalized payload dictionary and returns a result, or a
    ``(result, status_code)`` pair when it needs to override the route default.
    """

    if not callable(provider):
        raise TypeError(f"Provider for {operation_id} must be callable")
    FEATURE_OPERATION_PROVIDERS[operation_id] = provider


def invoke_feature(operation_id: str, payload: Mapping[str, Any]) -> Any:
    """Call the provider registered for an operation with its request payload.

    Raises APIError with HTTP 503 when no feature has registered that operation.
    """

    provider = FEATURE_OPERATION_PROVIDERS.get(operation_id)
    if provider is None:
        raise APIError(
            "FEATURE_UNAVAILABLE",
            f"No implementation is registered for operation {operation_id}",
            503,
        )
    return provider(payload)