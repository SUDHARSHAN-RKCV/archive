from flask import Flask, render_template, jsonify
from apscheduler.schedulers.background import BackgroundScheduler
import requests
import pytz
from datetime import datetime
import threading

app = Flask(__name__)

# --- Configuration ---
API_KEY = 'KnLeVXkXWIGdQUVCHDhgpSOQ0ixU'
HARDCODED_DOMAIN = 'Scipher.io' # Replace with your domain
API_URL = f'https://api.securityscorecard.io/companies/{HARDCODED_DOMAIN}'
HEADERS = {
    'Accept': 'application/json',
    'Authorization': f'Token {API_KEY}'
}

# Store latest data in global variable
latest_data = {"data": None, "error": None}

# Lock for thread-safe access
data_lock = threading.Lock()

# --- Background Job ---
def fetch_data():
    global latest_data
    try:
        response = requests.get(API_URL, headers=HEADERS)
        with data_lock:
            if response.status_code == 200:
                latest_data = {"data": response.json(), "error": None}
            else:
                latest_data = {"data": None, "error": f"{response.status_code}: {response.text}"}
        print(f"[{datetime.now()}] Data updated.")
    except Exception as e:
        with data_lock:
            latest_data = {"data": None, "error": str(e)}

# Scheduler to run every hour starting at 00:00 IST
def start_scheduler():
    ist = pytz.timezone('Asia/Kolkata')
    scheduler = BackgroundScheduler(timezone=ist)
    scheduler.add_job(fetch_data, 'cron', minute=0)  # Every hour at 00 minutes
    scheduler.start()
    fetch_data()  # Run once at startup

# --- Flask Routes ---
@app.route('/')
def index():
    return render_template('index.html', domain=HARDCODED_DOMAIN)

@app.route('/api/data')
def api_data():
    with data_lock:
        return jsonify(latest_data)

# --- Main ---
if __name__ == '__main__':
    start_scheduler()
    app.run(debug=True)
