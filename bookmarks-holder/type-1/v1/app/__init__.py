# app/__init__.py
import os
from dotenv import load_dotenv
load_dotenv()

from pathlib import Path
from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

from .models import db, User
from .config import POSTGRES_URI
from .app import main
from .errors import register_error_handlers
from .security import register_security_features

login_manager = LoginManager()
secret_key = os.getenv("session_secret_key", "default")


def create_app():
    app = Flask(__name__)

    app.config['SECRET_KEY'] = secret_key
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv("POSTGRES_URI")  
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['APP_NAME'] = os.getenv("APP_NAME", "lob box")
    app.config['APP_VERSION'] = os.getenv("APP_VERSION", "2.90.25925")
    app.config['SUPPORT_EMAIL'] = os.getenv("SUPPORT_EMAIL", "lob.support@gmail.com")

    db.init_app(app)
    register_error_handlers(app)
    register_security_features(app)

    login_manager.init_app(app)
    login_manager.login_message = "Please sign in to continue."
    login_manager.login_message_category = "info"
    login_manager.login_view = 'main.login'

    @app.context_processor
    def inject_app_name():
        return {'app_name': app.config.get('APP_NAME', 'lob box')}

    @app.context_processor
    def inject_app_version():
        return {'app_version': app.config.get('APP_VERSION', 'APP VERSION')}

    @app.context_processor
    def inject_support_email():
        return {'support_email': app.config.get('SUPPORT_EMAIL', 'lob.support@gmail.com')}

    print("SECRET KEY:", app.config.get("SECRET_KEY"))

    from .errors import errors
    from .app import main
    from .auths import auth

    app.register_blueprint(main)
    app.register_blueprint(auth)
    app.register_blueprint(errors)

    return app


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(user_id)