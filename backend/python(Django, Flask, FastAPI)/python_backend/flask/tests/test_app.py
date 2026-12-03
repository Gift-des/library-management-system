from app import create_app


def test_health_endpoint():
    app = create_app({"TESTING": True})
    app.extensions["database_health"] = lambda: {"status": "connected"}
    client = app.test_client()

    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "connected"}

    versioned = client.get("/v1/health")
    assert versioned.status_code == 200


def test_shared_error_payload():
    app = create_app({"TESTING": True})
    response = app.test_client().get("/missing-route")
    assert response.status_code == 404
    payload = response.get_json()
    assert payload["code"] == "NOT_FOUND"
    assert "message" in payload


def test_contract_registers_all_documented_operations():
    app = create_app({"TESTING": True})
    rules = [rule.rule for rule in app.url_map.iter_rules()]

    assert "/health" in rules
    assert "/auth/login" in rules
    assert "/books/<int:bookId>" in rules
    assert "/external/students/verify" in rules
    assert "/payments/mpesa/initiate" in rules
    assert "/ai/recommendations/<int:memberId>" in rules
    assert "/v1/notifications/sms" in rules
    assert app.extensions["openapi_operation_count"] == 44


def test_public_login_validates_required_contract_fields():
    app = create_app({"TESTING": True})
    response = app.test_client().post("/auth/login", json={})
    assert response.status_code == 400
    assert response.get_json()["code"] == "BAD_REQUEST"


def test_protected_route_requires_bearer_token():
    app = create_app({"TESTING": True})
    response = app.test_client().get("/books")
    assert response.status_code == 401
    assert response.get_json()["code"] == "UNAUTHORIZED"


def test_registered_feature_provider_handles_login():
    from features.api_gateway.interface import register_feature_provider

    app = create_app({"TESTING": True})
    register_feature_provider("login", lambda payload: {
        "token": "test-token",
        "memberId": 1,
        "role": "member",
    })

    response = app.test_client().post(
        "/auth/login",
        json={"email": "student1@example.com", "password": "password"},
    )
    assert response.status_code == 200
    assert response.get_json()["token"] == "test-token"
