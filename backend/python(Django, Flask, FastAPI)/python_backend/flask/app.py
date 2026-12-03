"""Flask application factory and process entry point."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask

from features.api_gateway.gateway import initialize_gateway


PROJECT_ROOT = Path(__file__).resolve().parents[4]


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        TESTING=False,
        LOG_LEVEL=os.getenv("LOG_LEVEL", "INFO"),
        OPENAPI_SPEC_PATH=str(PROJECT_ROOT / "library-openapi-spec.yaml"),
    )
    if test_config:
        app.config.update(test_config)

    initialize_gateway(app)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "3000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
