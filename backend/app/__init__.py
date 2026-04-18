from flask import Flask, jsonify, redirect, request, url_for
from flask_cors import CORS
from config import config
from .models import db
import os

def create_app(config_name='development'):
    """Application factory"""
    app = Flask(__name__)

    # Load config
    app.config.from_object(config[config_name])

    # Initialize extensions
    db.init_app(app)
    CORS(app)

    # Create upload folder
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['FAISS_INDEX_PATH'], exist_ok=True)
    os.makedirs(app.config['LEGAL_FAISS_INDEX_PATH'], exist_ok=True)
    os.makedirs(app.config['LAW_DOCUMENTS_PATH'], exist_ok=True)

    # Register blueprints
    from .routes.auth import auth_bp
    from .routes.cases import cases_bp
    from .routes.documents import documents_bp, upload_document
    from .routes.ai_assistant import ai_bp
    from .routes.deadlines import deadlines_bp
    from .utils.auth_utils import get_current_user

    app.register_blueprint(auth_bp)
    app.register_blueprint(cases_bp, url_prefix='/cases')
    app.register_blueprint(documents_bp, url_prefix='/documents')
    app.register_blueprint(ai_bp, url_prefix='/ai')
    app.register_blueprint(deadlines_bp, url_prefix='/deadlines')
    app.add_url_rule('/upload', endpoint='root_upload', view_func=upload_document, methods=['POST'])

    # Create tables
    with app.app_context():
        from .services.auth_service import seed_state_bar_council_records
        db.create_all()
        seed_state_bar_council_records()

    def _landing_endpoint():
        return 'cases.dashboard' if get_current_user() else 'auth.login'

    def _is_browser_navigation():
        return (
            request.method in ('GET', 'HEAD')
            and request.accept_mimetypes.best == 'text/html'
            and not request.path.startswith('/static/')
        )

    @app.route('/')
    def index():
        return redirect(url_for(_landing_endpoint()))

    @app.route('/dashboard')
    def dashboard_redirect():
        return redirect(url_for('cases.dashboard'))

    @app.errorhandler(404)
    def handle_not_found(_error):
        if _is_browser_navigation():
            return redirect(url_for(_landing_endpoint()))
        return jsonify({'error': 'Not found'}), 404

    return app
