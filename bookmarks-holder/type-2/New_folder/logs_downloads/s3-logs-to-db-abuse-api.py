import os
import json
import requests
import psycopg2
import boto3
import schedule
import time
from datetime import datetime
from collections import defaultdict
from dotenv import load_dotenv

# downloads new log files from s3 adds extention
# crossrefrences ips in internal table and abuse ip 
# appends data to table
# auto runs every 6 hours once

load_dotenv()

# ENV Vars
DB_CONFIG = {
    "host": os.getenv("PG_HOST"),
    "port": os.getenv("PG_PORT"),
    "user": os.getenv("PG_USER"),
    "password": os.getenv("PG_PASSWORD"),
    "database": os.getenv("PG_DATABASE"),
}
ABUSEIPDB_API_KEY = os.getenv("ABUSEIPDB_API_KEY")
S3_BUCKETS = [b.strip() for b in os.getenv("S3_BUCKETS", "").split(",")]
AWS_REGION = os.getenv("AWS_REGION")
LOCAL_LOG_DIR = "logs"
SCHEMA = '"SOC-db"'
TABLE = 'local_ip_table'

CREATE_TABLE_QUERY = f"""
CREATE SCHEMA IF NOT EXISTS {SCHEMA};

CREATE TABLE IF NOT EXISTS {SCHEMA}.{TABLE} (
    ip VARCHAR(45) PRIMARY KEY,
    last_seen TIMESTAMP,
    allows INTEGER,
    denies INTEGER,
    abuse_confidence INTEGER,
    country VARCHAR(10),
    isp TEXT,
    total_reports INTEGER
);
"""

UPSERT_QUERY = f"""
INSERT INTO {SCHEMA}.{TABLE}
(ip, last_seen, allows, denies, abuse_confidence, country, isp, total_reports)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (ip) DO UPDATE SET
    last_seen = EXCLUDED.last_seen,
    allows = {TABLE}.allows + EXCLUDED.allows,
    denies = {TABLE}.denies + EXCLUDED.denies,
    abuse_confidence = EXCLUDED.abuse_confidence,
    country = EXCLUDED.country,
    isp = EXCLUDED.isp,
    total_reports = EXCLUDED.total_reports;
"""

def download_new_logs_from_s3():
    os.makedirs(LOCAL_LOG_DIR, exist_ok=True)
    s3 = boto3.client("s3", region_name=AWS_REGION)
    new_files = []

    for bucket in S3_BUCKETS:
        tracker_file = f"processed_{bucket}.txt"
        processed_files = set()
        if os.path.exists(tracker_file):
            with open(tracker_file, "r") as f:
                processed_files = set(line.strip() for line in f)

        print(f"[*] Checking S3 bucket: {bucket}")
        try:
            objects = s3.list_objects_v2(Bucket=bucket).get("Contents", [])
            for obj in objects:
                key = obj["Key"]
                if not key.endswith(".log") and key not in processed_files:
                    filename = f"{bucket.replace('.', '_')}__{os.path.basename(key)}.log"
                    filepath = os.path.join(LOCAL_LOG_DIR, filename)
                    s3.download_file(bucket, key, filepath)
                    new_files.append(filename)
                    with open(tracker_file, "a") as f:
                        f.write(f"{key}\n")
                    print(f"[+] Downloaded: {filename}")
        except Exception as e:
            print(f"[!] Failed to process bucket {bucket}: {e}")
    return new_files

def fetch_existing_ips_with_high_confidence():
    conn = psycopg2.connect(**DB_CONFIG)
    cursor = conn.cursor()
    cursor.execute(f"SELECT ip FROM {SCHEMA}.{TABLE} WHERE abuse_confidence >= 45")
    known_ips = {row[0] for row in cursor.fetchall()}
    cursor.close()
    conn.close()
    return known_ips

def parse_logs(directory, new_files):
    ip_data = defaultdict(lambda: {"last_seen": "1970-01-01 00:00:00", "allows": 0, "denies": 0})
    for file in new_files:
        path = os.path.join(directory, file)
        with open(path, "r") as f:
            for line in f:
                try:
                    log = json.loads(line.strip())
                    ip = log.get("httpRequest", {}).get("clientIp")
                    action = log.get("action", "").upper()
                    ts_epoch = log.get("timestamp")
                    if ip and ts_epoch:
                        ts = datetime.utcfromtimestamp(ts_epoch / 1000).strftime("%Y-%m-%d %H:%M:%S")
                        if ts > ip_data[ip]["last_seen"]:
                            ip_data[ip]["last_seen"] = ts
                        if action == "ALLOW":
                            ip_data[ip]["allows"] += 1
                        elif action == "BLOCK":
                            ip_data[ip]["denies"] += 1
                except json.JSONDecodeError:
                    continue
    return ip_data

def query_abuseipdb(ip):
    headers = {
        "Key": ABUSEIPDB_API_KEY,
        "Accept": "application/json"
    }
    params = {
        "ipAddress": ip,
        "maxAgeInDays": "90"
    }
    try:
        response = requests.get("https://api.abuseipdb.com/api/v2/check", headers=headers, params=params)
        response.raise_for_status()
        data = response.json()["data"]
        return {
            "abuse_confidence": data["abuseConfidenceScore"],
            "country": data.get("countryCode", ""),
            "isp": data.get("isp", ""),
            "total_reports": data.get("totalReports", 0)
        }
    except Exception as e:
        print(f"[!] Error querying AbuseIPDB for {ip}: {e}")
        return {"abuse_confidence": 0, "countryName": "", "isp": "", "total_reports": 0}

def update_db(records, known_ips):
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute(CREATE_TABLE_QUERY)

    for ip, details in records.items():
        if ip in known_ips:
            print(f"[=] Skipping IP {ip} (abuse_confidence ≥ 45)")
            continue

        abuse = query_abuseipdb(ip)
        try:
            cur.execute(UPSERT_QUERY, (
                ip,
                datetime.strptime(details["last_seen"], "%Y-%m-%d %H:%M:%S"),
                details["allows"],
                details["denies"],
                abuse["abuse_confidence"],
                abuse["country"],
                abuse["isp"],
                abuse["total_reports"]
            ))
            conn.commit()
        except Exception as e:
            print(f"[!] DB error for {ip}: {e}")
            conn.rollback()

    cur.close()
    conn.close()

def process():
    print(f"\n[⏳] Running log ingestion job at {datetime.now()}")
    new_files = download_new_logs_from_s3()
    if not new_files:
        print("[!] No new log files to process.")
        return
    known_ips = fetch_existing_ips_with_high_confidence()
    records = parse_logs(LOCAL_LOG_DIR, new_files)
    update_db(records, known_ips)
    print("[✓] Job completed.")

# Schedule every 3 hours
schedule.every(6).hours.do(process)

if __name__ == "__main__":
    process()  # Run immediately
    while True:
        schedule.run_pending()
        time.sleep(60)
