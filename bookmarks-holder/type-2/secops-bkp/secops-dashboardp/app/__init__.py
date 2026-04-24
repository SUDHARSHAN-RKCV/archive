# app/__init__.py
import os
from pathlib import Path
from flask import Flask,render_template
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from dotenv import load_dotenv
from app.main import health
from app.models import db, User
from app.config import POSTGRES_URI

load_dotenv()

login_manager = LoginManager()
secret_key = os.getenv("session_secret_key")

# Global constant for file manager base path
BASE_DIR = Path(__file__).resolve().parent / "static" / "sources"
cached_data = {}
cached_chart_data = []

def create_app():
    app = Flask(__name__, static_folder="static", template_folder="templates")
    
    app.config['SECRET_KEY'] = secret_key
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv("POSTGRES_URI")
    app.config['schema_name'] = os.getenv("schema_name", "secops_db_dash")
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['BASE_DIR'] = BASE_DIR  # Store path globally
    app.config['track_modifications'] = True
    app.config['APP_NAME'] = os.getenv("APP_NAME", "Scipher Gaurdz")
    app.config['APP_VERSION'] = os.getenv("APP_VERSION", "2.90.25925")
    app.config['SUPPORT_EMAIL'] = os.getenv("SUPPORT_EMAIL", "scipher.support@vestas.com")
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'main.login'
    @app.context_processor
    def inject_app_name():
        return {'app_name': app.config.get('APP_NAME', 'APP NAME') }
    @app.context_processor
    def inject_app_version():
        return {'app_version': app.config.get('APP_VERSION', 'APP VERSION') }
    @app.context_processor
    def inject_support_email():
        return {'support_email': app.config.get('SUPPORT_EMAIL', 'scipher.support@vestas.com') }
    # Register blueprints
    from app.main.routes import main
    from app.main.errors import errors
    from app.main.health import health

    app.register_blueprint(main)
    app.register_blueprint(errors)
    app.register_blueprint(health)


    return app

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(user_id)
