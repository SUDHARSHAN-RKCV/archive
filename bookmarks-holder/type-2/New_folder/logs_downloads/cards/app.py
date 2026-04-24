from flask import Flask, render_template, jsonify, request, send_file
from apscheduler.schedulers.background import BackgroundScheduler
import requests 
import psycopg2
import pandas as pd
import io
import os
from datetime import datetime

app = Flask(__name__)

# --- CONFIG ---
SSC_API_KEY = 'KnLeVXkXWIGdQUVCHDhgpSOQ0ixU'
#SSC_API_KEY = os.getenv("SSC_API_KEY", "your_api_key_here")
SSC_API_URL = "https://api.securityscorecard.io/companies/{domain}"
POSTGRES_URI = "postgresql://postgres:passq123@localhost:5432/postgres"

# --- GLOBAL CACHES ---
cached_data = {}
cached_chart_data = []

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

# --- DOWNLOAD CSV ---
def download_data(start, end):
    conn = psycopg2.connect(POSTGRES_URI)
    query = """
        SELECT *
        FROM "SOC-db"."local_ip_table"
        WHERE timestamp && daterange(%s::date, %s::date, '[]');

    """
    df = pd.read_sql(query, conn, params=[start, end])
    conn.close()
    return df.to_csv(index=False)

# --- SCHEDULER SETUP ---
def scheduled_tasks():
    fetch_security_data()
    fetch_country_data()

scheduler = BackgroundScheduler()
scheduler.add_job(scheduled_tasks, 'interval', hours=12)
scheduler.start()

# --- FLASK ROUTES ---
@app.route("/")
def home():
    return render_template("index.html")

@app.route("/api/ssc")
def ssc_data():
    return jsonify(cached_data)

@app.route("/api/chart")
def chart_data():
    return jsonify(cached_chart_data)

@app.route("/api/download", methods=["POST"])
def download():
    if not request.form.get("authenticated"):  # Replace with real auth check
        return "Unauthorized", 401
    start = request.form["start"]
    end = request.form["end"]
    csv_data = download_data(start, end)
    return send_file(io.BytesIO(csv_data.encode()), mimetype="text/csv", as_attachment=True, download_name="country_data.csv")

if __name__ == "__main__":
    scheduled_tasks()  # Initial data pull
    app.run(debug=True)
