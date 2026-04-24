# app/__init__.py

from flask import Flask
from datetime import datetime
from dotenv import load_dotenv
import os
import requests
from app.main import routes 
load_dotenv()

secret_key = os.getenv("session_secret_key")


# --- GLOBAL CACHES ---
cached_data = {}

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = secret_key
    from app.main.routes import main
    app.register_blueprint(main)

    return app

