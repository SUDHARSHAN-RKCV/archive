# app/__init__.py

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from app.models import db, User
import psycopg2
from datetime import datetime
import pandas as pd

login_manager = LoginManager()

POSTGRES_URI = "postgresql://postgres:passq123@localhost:5432/postgres"

# --- GLOBAL CACHES ---
cached_data = {}
cached_chart_data = []

def create_app():
    app = Flask(__name__)
    
    app.config['SECRET_KEY'] = 'your-secret-key'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:passq123@localhost/postgres'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)
    last_modified_on = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    login_manager.init_app(app)
    login_manager.login_view = 'main.login'  # update as needed

    from app.main.routes import main
    app.register_blueprint(main)

    return app

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(user_id)
# --- SECURITYSCORECARD FETCH ---
def fetch_security_data(domain="scipher.io"):
    headers = {"Authorization": f"Token {SSC_API_KEY}"}
    response = requests.get(SSC_API_URL.format(domain=domain), headers=headers)
    if response.status_code == 200:
        data = response.json()
        global cached_data
        cached_data = {
            "name": data.get("domain", "N/A"),
            "grade": data.get("grade", "N/A"),
            "score": data.get("score", 0),
            "issues": data.get("issues", []),
            "factors": data.get("factors", [])
        }

# --- DATABASE FETCH ---
def fetch_country_data():
    global cached_chart_data
    try:
        conn = psycopg2.connect(POSTGRES_URI)
        query = """
            SELECT country, SUM(allows) as allows, SUM(denies) as denies
            FROM "SOC-db"."local_ip_table"
            WHERE last_seen >= NOW() - INTERVAL '44 hours'
            
            GROUP BY country
            ORDER BY (SUM(allows) + SUM(denies)) DESC
            
            LIMIT 10;
        """
        cached_chart_data = pd.read_sql(query, conn).to_dict(orient="records")
        conn.close()
    except Exception as e:
        print("Database error:", e)