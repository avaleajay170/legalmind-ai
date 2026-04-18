from flask import Flask
from flask_login import LoginManager
from flask_cors import CORS
from config import config
from app.models import db, User
import os

login_manager = LoginManager()

def create_app(config_name='development'):
    """Application factory"""
    app = Flask(__name__)
    
    # Load config
    app.config.from_object(config[config_name])
    
    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    CORS(app)
    
    # Create upload folder
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    # User loader for Flask-Login
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
    
    login_manager.login_view = 'auth.login'
    
    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.cases import cases_bp
    from app.routes.documents import documents_bp
    from app.routes.ai_assistant import ai_bp
    from app.routes.deadlines import deadlines_bp
    
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(cases_bp, url_prefix='/cases')
    app.register_blueprint(documents_bp, url_prefix='/documents')
    app.register_blueprint(ai_bp, url_prefix='/ai')
    app.register_blueprint(deadlines_bp, url_prefix='/deadlines')
    
    # Create tables
    with app.app_context():
        db.create_all()
    
    return app
