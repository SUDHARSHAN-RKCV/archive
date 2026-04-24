import json
import os
import boto3
import requests
import psycopg2
from datetime import datetime
from psycopg2 import sql
from apscheduler.schedulers.blocking import BlockingScheduler

# Configuration
S3_BUCKET_NAME = 'your-s3-bucket-name'
DB_PARAMS = {
    'dbname': 'postgres',
    'user': 'postgres',
    'password': 'passq123',
    'host': 'localhost',
    'port': '5432'
}
ABUSEIPDB_API_KEY = '12e00173b04c5c9ce5f09ab212b864204e0d8e474a56101a10382c60429cb3533ace18bb1b577baa'
ABUSEIPDB_URL = 'https://api.abuseipdb.com/api/v2/check'
IP_DB_TABLE = 'ip_reports'

# Initialize AWS S3 client
s3_client = boto3.client('s3')

# Initialize PostgreSQL connection
conn = psycopg2.connect(**DB_PARAMS)
cur = conn.cursor()

# Create table if it doesn't exist
cur.execute(f"""
    CREATE TABLE IF NOT EXISTS {IP_DB_TABLE} (
        ip VARCHAR PRIMARY KEY,
        abuse_confidence_score INT,
        country_name VARCHAR,
        isp VARCHAR,
        total_reports INT,
        last_reported_at TIMESTAMP
    );
""")
conn.commit()

def fetch_logs_from_s3():
    """Fetch log files from S3 bucket."""
    logs = []
    paginator = s3_client.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=S3_BUCKET_NAME):
        for obj in page.get('Contents', []):
            key = obj['Key']
            if not key.endswith('.log'):
                key += '.log'
            file_obj = s3_client.get_object(Bucket=S3_BUCKET_NAME, Key=key)
            logs.append(file_obj['Body'].read().decode('utf-8'))
    return logs

def process_logs(logs):
    """Process logs to extract unique IPs."""
    unique_ips = set()
    for log in logs:
        for line in log.splitlines():
            try:
                data = json.loads(line)
                client_ip = data.get('httpRequest', {}).get('client')
                if client_ip:
                    unique_ips.add(client_ip)
            except json.JSONDecodeError:
                continue
    return unique_ips

def fetch_abuseipdb_data(ip):
    """Fetch data from AbuseIPDB."""
    headers = {'Key': ABUSEIPDB_API_KEY, 'Accept': 'application/json'}
    params = {'ipAddress': ip}
    response = requests.get(ABUSEIPDB_URL, headers=headers, params=params)
    return response.json()

def insert_ip_data(ip_data):
    """Insert IP data into PostgreSQL."""
    for ip, data in ip_data.items():
        if data['abuse_confidence_score'] > 45:
            cur.execute(f"""
                INSERT INTO {IP_DB_TABLE} (ip, abuse_confidence_score, country_name, isp, total_reports, last_reported_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (ip) DO NOTHING;
            """, (
                ip,
                data['abuse_confidence_score'],
                data['country_name'],
                data['isp'],
                data['total_reports'],
                data['last_reported_at']
            ))
            conn.commit()

def main():
    """Main function to fetch logs, process them, and update the database."""
    logs = fetch_logs_from_s3()
    unique_ips = process_logs(logs)
    ip_data = {}
    for ip in unique_ips:
        cur.execute(f"SELECT * FROM {IP_DB_TABLE} WHERE ip = %s;", (ip,))
        if not cur.fetchone():
            abuse_data = fetch_abuseipdb_data(ip)
            ip_data[ip] = {
                'abuse_confidence_score': abuse_data['data']['abuseConfidenceScore'],
                'country_name': abuse_data['data']['countryName'],
                'isp': abuse_data['data']['isp'],
                'total_reports': abuse_data['data']['totalReports'],
                'last_reported_at': datetime.strptime(abuse_data['data']['lastReportedAt'], '%Y-%m-%dT%H:%M:%S.%fZ')
            }
    insert_ip_data(ip_data)

if __name__ == '__main__':
    main()

    # Schedule the script to run every 12 hours
    scheduler = BlockingScheduler()
    scheduler.add_job(main, 'interval', hours=12)
    scheduler.start()
