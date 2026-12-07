from flask import Flask, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from database import initialize_db
from routes.fish import fish_bp
from routes.messages import messages_bp
from routes.orders import orders_bp
from routes.users import users_bp


def create_app():
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object("config")
    initialize_db()
    app.register_blueprint(users_bp)
    app.register_blueprint(fish_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(messages_bp)

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return jsonify({"error": "Upload is too large. Fish photos may be 5 MiB and audio recordings 10 MiB."}), 413

    @app.after_request
    def add_frontend_cors_headers(response):
        origin = request.headers.get("Origin")
        if origin and origin == app.config["FRONTEND_ORIGIN"]:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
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
    app.run(debug=True)

