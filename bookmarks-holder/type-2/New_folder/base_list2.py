import os
import json
import boto3
from openpyxl import Workbook, load_workbook
import requests

# === Config ===
# === aws === 
AWS_ACCESS_KEY = '444'  # Replace with actual key
AWS_SECRET_KEY = '444'  # Replace with actual key
AWS_REGION = 'eu-west-1'
BUCKETS = ['aws-waf-logs-fx-prod']
# === local === 
BASE_DOWNLOAD_DIR = './logs_downloads'
EXCEL_PATH = 'client_ips.xlsx'
SHEET_NAME = 'Client IPs'
# === ipdb === 
API_KEY = '4444'  # AbuseIPDB key
API_URL = 'https://api.abuseipdb.com/api/v2/check'

# === Setup ===
os.makedirs(BASE_DOWNLOAD_DIR, exist_ok=True)
s3 = boto3.client(
    's3',
    aws_access_key_id=AWS_ACCESS_KEY,
    aws_secret_access_key=AWS_SECRET_KEY,
    region_name=AWS_REGION
)

ip_stats = {}  # {ip: {"allow": count, "block": count}}
bucket_file_map = {}
total_new_files = 0

print("\n🔍 Pre-check: Scanning for new files...\n")

# === Pre-check for new files ===
for bucket in BUCKETS:
    local_dir = os.path.join(BASE_DOWNLOAD_DIR, bucket)
    os.makedirs(local_dir, exist_ok=True)

    new_files = []
    paginator = s3.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=bucket):
        for obj in page.get('Contents', []):
            key = obj['Key']
            filename = os.path.basename(key) + '.log'
            local_path = os.path.join(local_dir, filename)

            if not os.path.exists(local_path):
                new_files.append((key, local_path))

    bucket_file_map[bucket] = new_files
    print(f"📦 {bucket}: {len(new_files)} new file(s) to be downloaded.")
    total_new_files += len(new_files)

print(f"\n📊 Total new files across all buckets: {total_new_files}\n")

# === Download & Process ===
for bucket, files in bucket_file_map.items():
    for key, local_path in files:
        try:
            s3.download_file(bucket, key, local_path)
            print(f"⬇️  Downloaded: {bucket}/{key}.log")

            with open(local_path, 'r') as f:
                for line in f:
                    try:
                        log_entry = json.loads(line.strip())
                        client_ip = log_entry.get("httpRequest", {}).get("clientIp")
                        action = log_entry.get("action", "").lower()

                        if client_ip:
                            if client_ip not in ip_stats:
                                ip_stats[client_ip] = {"allow": 0, "block": 0}
                            if action in ip_stats[client_ip]:
                                ip_stats[client_ip][action] += 1
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            print(f"⚠️ Error downloading {key} from {bucket}: {e}")

# === Write initial Excel ===
wb = Workbook()
ws = wb.active
ws.title = SHEET_NAME
ws.append(['Client IP', 'Allow Count', 'Block Count'])

for ip in sorted(ip_stats):
    ws.append([ip, ip_stats[ip]['allow'], ip_stats[ip]['block']])

wb.save(EXCEL_PATH)
print(f"\n✅ Extracted {len(ip_stats)} unique IPs with allow/block counts to: {EXCEL_PATH}")

# === Enrich with AbuseIPDB ===
wb = load_workbook(EXCEL_PATH)
ws = wb[SHEET_NAME]

headers = ['Client IP', 'Allow Count', 'Block Count', 'total_Reports',
           'abuse_confidence %', 'city', 'country', 'domain', 'last_reported']

# Ensure headers exist
for col, header in enumerate(headers, start=1):
    ws.cell(row=1, column=col, value=header)

# Enrich IPs
for row in range(2, ws.max_row + 1):
    ip = ws.cell(row=row, column=1).value
    if not ip:
        continue

    print(f"🔍 Checking IP: {ip}")

    try:
        response = requests.get(
            API_URL,
            params={'ipAddress': ip, 'maxAgeInDays': 365},
            headers={'Accept': 'application/json', 'Key': API_KEY},
            timeout=10
        )

        if response.status_code == 200:
            data = response.json().get('data', {})
            ws.cell(row=row, column=4, value=data.get('abuseConfidenceScore'))
            ws.cell(row=row, column=5, value=data.get('totalReports'))
            ws.cell(row=row, column=6, value=data.get('lastReportedAt'))
            ws.cell(row=row, column=7, value=data.get('countryName'))
            ws.cell(row=row, column=8, value=data.get('countryCode'))
            ws.cell(row=row, column=9, value=data.get('domain'))
        else:
            print(f"⚠️ Failed to retrieve IP: {ip} - Status: {response.status_code}")
    except Exception as e:
        print(f"❌ Error checking {ip}: {e}")

wb.save(EXCEL_PATH)
print(f"\n✅ Enriched IP data saved to: {EXCEL_PATH}")