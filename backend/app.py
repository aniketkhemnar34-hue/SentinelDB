from flask import Flask, jsonify
from flask_cors import CORS
from config import Config
from db import check_connection
from routes.wallets import wallets_bp
from routes.agents import agents_bp
from routes.budgets import budgets_bp
from routes.transactions import transactions_bp
from routes.dashboard import dashboard_bp
from routes.approvals import approvals_bp
from routes.audit import audit_bp


def create_app():
    app = Flask(__name__)
    # Local dev: only allow the frontend origin you actually use
    CORS(app, origins=["http://localhost:3000", "http://127.0.0.1:3000",
                       "http://localhost:5173", "http://127.0.0.1:5173"])

    # Register blueprints
    app.register_blueprint(wallets_bp)
    app.register_blueprint(agents_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(approvals_bp)
    app.register_blueprint(audit_bp)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "service": "SentinelDB API"}), 200

    @app.get("/api/health/db")
    def health_db():
        try:
            if check_connection():
                return jsonify({"status": "ok", "database": "connected"}), 200
            return jsonify({"status": "error", "message": "Database check failed"}), 503
        except Exception:
            # Never expose passwords, connection strings or stack traces
            return jsonify({"status": "error", "message": "Database unavailable"}), 503

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"status": "error", "message": "Not found"}), 404

    @app.errorhandler(500)
    def server_error(e):
        return jsonify({"status": "error", "message": "Internal server error"}), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=Config.FLASK_HOST, port=Config.FLASK_PORT, debug=True)
