#config.py
import os
import psycopg2
from dotenv import load_dotenv
from urllib.parse import urlparse
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

load_dotenv()

def is_db_reachable(db_uri):
    try:
        parsed = urlparse(db_uri)
        conn = psycopg2.connect(
            dbname=parsed.path[1:],  # strip leading slash
            user=parsed.username,
            password=parsed.password,
            host=parsed.hostname,
            port=parsed.port or 5432,
            connect_timeout=3
        )
        conn.close()
        return True
    except Exception:
        return False

# Fallback logic
PG_DMZ_URI = os.getenv("POSTGRES_URI")
PG_LOCAL_URI = os.getenv("POSTGRES_local_URI")

if is_db_reachable(PG_DMZ_URI):
    POSTGRES_URI = PG_DMZ_URI
else:
    POSTGRES_URI = PG_LOCAL_URI




load_dotenv()
class Config:
    secret_key = os.getenv("SECRET_KEY")
    team_links=os.getenv("xl_file")
    PUBLIC_SHEETS = ["roc","apac","csm"] 