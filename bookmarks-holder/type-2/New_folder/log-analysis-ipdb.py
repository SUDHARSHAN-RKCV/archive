import os
import json
import time
import sqlite3
import requests
import pandas as pd
from datetime import datetime
from collections import defaultdict

# --- Configuration ---
LOG_DIRECTORY = "./logs_downloads/aws-waf-logs-fx-prod"
EXCEL_OUTPUT = "log_output.xlsx"
DB_FILE = "ip_data.db"
ABUSEIPDB_API_KEY = "YOUR_ABUSEIPDB_API_KEY"  # Replace with your actual API key
ABUSEIPDB_URL = "https://api.abuseipdb.com/api/v2/check"
DAILY_IP_QUERY_LIMIT = 999
QUERY_INTERVAL_SECONDS = 21600  # 6 hours

# --- Initialize SQLite DB ---
def initialize_db():
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS ip_info (
            ip TEXT PRIMARY KEY,
            total_blocks INTEGER,
            total_allows INTEGER,
            abuse_confidence INTEGER,
            total_reports INTEGER,
            last_reported TEXT,
            country TEXT,
            country_code TEXT,
            domain TEXT
        )''')
        conn.commit()

# --- Normalize file extensions ---
def normalize_log_file_extensions(directory):
    for filename in os.listdir(directory):
        full_path = os.path.join(directory, filename)
        if os.path.isfile(full_path) and '.' not in filename:
            os.rename(full_path, full_path + ".log")

# --- Convert timestamp to datetime ---
def convert_timestamp(ts):
    try:
        return datetime.utcfromtimestamp(int(ts[:10])).strftime('%Y-%m-%d %H:%M:%S')
    except:
        return ts

# --- Flatten nested JSON ---
def flatten_json(y):
    out = {}

    def flatten(x, name=''):
        if isinstance(x, dict):
            for a in x:
                flatten(x[a], f'{name}{a}.')
        elif isinstance(x, list):
            for i, a in enumerate(x):
                flatten(a, f'{name}{i}.')
        else:
            out[name[:-1]] = x

    flatten(y)
    return out

# --- Parse logs and extract fields ---
def parse_logs(directory):
    normalize_log_file_extensions(directory)
    logs = []
    for filename in os.listdir(directory):
        if filename.endswith(".log"):
            with open(os.path.join(directory, filename), 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    try:
                        raw = json.loads(line.strip())
                        flat = flatten_json(raw)
                        log_entry = {
                            'timestamp': convert_timestamp(flat.get('timestamp', '')),
                            'action': flat.get('action', ''),
                            'httpRequest.clientIp': flat.get('httpRequest.clientIp', ''),
                            'httpRequest.host': flat.get('httpRequest.host', ''),
                            'httpRequest.uri': flat.get('httpRequest.uri', ''),
                            'httpRequest.httpMethod': flat.get('httpRequest.httpMethod', '')
                        }
                        logs.append(log_entry)
                    except json.JSONDecodeError:
                        continue
    return logs

# --- Check if IP exists and is stale or low confidence ---
def should_query_abuseipdb(ip):
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT abuse_confidence FROM ip_info WHERE ip=?", (ip,))
        row = cursor.fetchone()
        return (not row) or (row[0] is not None and row[0] < 60)

# --- Query AbuseIPDB and update DB ---
def query_abuseipdb(ip):
    headers = {
        'Key': ABUSEIPDB_API_KEY,
        'Accept': 'application/json'
    }
    params = {
        'ipAddress': ip,
        'maxAgeInDays': '90'
    }
    try:
        response = requests.get(ABUSEIPDB_URL, headers=headers, params=params)
        data = response.json().get('data', {})
        return {
            'ip': ip,
            'abuse_confidence': data.get('abuseConfidenceScore', 0),
            'total_reports': data.get('totalReports', 0),
            'last_reported': data.get('lastReportedAt', ''),
            'country': data.get('countryName', ''),
            'country_code': data.get('countryCode', ''),
            'domain': data.get('domain', '')
        }
    except Exception as e:
        print(f"Error querying AbuseIPDB for {ip}: {e}")
        return None

# --- Enrich data ---
def enrich_data_with_abuseipdb(logs):
    ip_stats = defaultdict(lambda: {'blocks': 0, 'allows': 0})
    for log in logs:
        ip = log['httpRequest.clientIp']
        if log['action'].lower() == 'block':
            ip_stats[ip]['blocks'] += 1
        else:
            ip_stats[ip]['allows'] += 1

    enriched_logs = []
    queried_today = 0
    missed_ips = []

    for log in logs:
        ip = log['httpRequest.clientIp']
        log_data = dict(log)  # make a copy

        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM ip_info WHERE ip=?", (ip,))
            row = cursor.fetchone()

        if row:
            db_data = dict(zip(['ip', 'total_blocks', 'total_allows', 'abuse_confidence', 'total_reports',
                                'last_reported', 'country', 'country_code', 'domain'], row))
        elif should_query_abuseipdb(ip) and queried_today < DAILY_IP_QUERY_LIMIT:
            api_data = query_abuseipdb(ip)
            if api_data:
                with sqlite3.connect(DB_FILE) as conn:
                    cursor = conn.cursor()
                    cursor.execute("REPLACE INTO ip_info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                   (ip, ip_stats[ip]['blocks'], ip_stats[ip]['allows'],
                                    api_data['abuse_confidence'], api_data['total_reports'],
                                    api_data['last_reported'], api_data['country'],
                                    api_data['country_code'], api_data['domain']))
                    conn.commit()
                db_data = api_data
                db_data.update({'total_blocks': ip_stats[ip]['blocks'], 'total_allows': ip_stats[ip]['allows']})
                queried_today += 1
            else:
                missed_ips.append(ip)
                continue
        else:
            missed_ips.append(ip)
            continue

        log_data.update({
            'abuse_confidence': db_data.get('abuse_confidence', ''),
            'total_reports': db_data.get('total_reports', ''),
            'last_reported': db_data.get('last_reported', ''),
            'country': db_data.get('country', ''),
            'country_code': db_data.get('country_code', ''),
            'domain': db_data.get('domain', ''),
            'total_blocks': db_data.get('total_blocks', 0),
            'total_allows': db_data.get('total_allows', 0),
        })
        enriched_logs.append(log_data)

    return enriched_logs

# --- Write to Excel ---
def write_to_excel(logs):
    df = pd.DataFrame(logs)
    df.to_excel(EXCEL_OUTPUT, index=False)

# --- Scheduler-safe run wrapper ---
def run_job():
    initialize_db()
    logs = parse_logs(LOG_DIRECTORY)
    enriched_logs = enrich_data_with_abuseipdb(logs)
    write_to_excel(enriched_logs)

# --- Optional continuous loop (use this or cron/task scheduler) ---
if __name__ == "__main__":
    while True:
        run_job()
        time.sleep(QUERY_INTERVAL_SECONDS)
