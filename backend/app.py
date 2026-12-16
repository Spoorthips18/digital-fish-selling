import sys
from pathlib import Path

from flask import Flask, jsonify, request, session
from werkzeug.exceptions import RequestEntityTooLarge

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from database import initialize_db
from routes.fish import fish_bp
from routes.messages import messages_bp
from routes.notifications import notifications_bp
from routes.orders import orders_bp
from routes.users import users_bp
from kannada_English.app import bp as kannada_english_bp


def create_app():
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object("config")
    initialize_db()
    app.register_blueprint(users_bp)
    app.register_blueprint(fish_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(messages_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(kannada_english_bp, url_prefix="/kannada-english")

    @app.before_request
    def require_login_for_kannada_english():
        if request.blueprint != "kannada_english":
            return None
        user_id = session.get("user_id")
        if user_id is None:
            return jsonify({"error": "Please log in first."}), 401
        from database import get_db_connection

        connection = get_db_connection()
        try:
            user = connection.execute(
                "SELECT role FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        finally:
            connection.close()
        if user is None:
            session.clear()
            return jsonify({"error": "Account not found. Please log in again."}), 401
        if request.endpoint == "kannada_english.fish_listing_draft" and user["role"] != "fisherman":
            return jsonify({"error": "A fisherman account is required for voice listing drafts."}), 403
        return None

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return jsonify({"error": "Upload is too large. Fish photos may be 5 MiB and audio recordings 10 MiB."}), 413

    @app.after_request
    def add_frontend_cors_headers(response):
        origin = request.headers.get("Origin")
        if origin and origin == app.config["FRONTEND_ORIGIN"]:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            response.vary.add("Origin")
        return response

    @app.get("/api/health")
    def health_check():
        """Return a small response to confirm that the API is running."""
        return jsonify({"status": "ok", "message": "Fish marketplace API is running"})

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True, port=8000)

