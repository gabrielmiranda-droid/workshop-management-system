from flask import Flask


def create_app() -> Flask:
    """Cria a aplicacao Flask com as rotas registradas."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "oficina-mecanica-secret-key"

    from .main import register_routes

    register_routes(app)
    return app
