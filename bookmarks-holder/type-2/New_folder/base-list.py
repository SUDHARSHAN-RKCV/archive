import os
import json
import boto3
from openpyxl import Workbook
import requests
from openpyxl import load_workbook

# === Unsafe: Embedded AWS credentials ===
AWS_ACCESS_KEY = ''
AWS_SECRET_KEY = ''
AWS_REGION = 'eu-west-1'  # Replace with your actual region

# === List of buckets to pull from ===
BUCKETS = ['aws-waf-logs-fx-prod']  # Add all your bucket names here comma seperated  'a','b','c'

# === Base directory for downloads ===
BASE_DOWNLOAD_DIR =  './logs_downloads'
os.makedirs(BASE_DOWNLOAD_DIR, exist_ok=True)

# === Initialize boto3 S3 client ===
s3 = boto3.client(
    's3',
    aws_access_key_id=AWS_ACCESS_KEY,
    aws_secret_access_key=AWS_SECRET_KEY,
    region_name=AWS_REGION
)

# === IP set ===
unique_ips = set()

# === Pre-check Phase ===
total_new_files = 0
bucket_file_map = {}

print("\n🔍 Pre-check: Scanning for new files...\n")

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

# === Download and Process Phase ===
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
                        if client_ip:
                            unique_ips.add(client_ip)
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            print(f"⚠️ Error downloading {key} from {bucket}: {e}")

# === Write to Excel ===
excel_path = 'client_ips.xlsx'
wb = Workbook()
ws = wb.active
ws.title = 'Client IPs'
ws.append(['Client IP'])

for ip in sorted(unique_ips):
    ws.append([ip])

wb.save(excel_path)
print(f"\n✅ Extracted {len(unique_ips)} unique IPs to: {excel_path}")
# === Config ===
API_KEY = '12e00173b04c5c9ce5f09ab212b864204e0d8e474a56101a10382c60429cb3533ace18bb1b577baa'  # Replace with your actual key
INPUT_EXCEL = 'client_ips.xlsx'
SHEET_NAME = 'Client IPs'

# === AbuseIPDB API Endpoint ===
API_URL = 'https://api.abuseipdb.com/api/v2/check'

# === Load workbook and sheet ===
wb = load_workbook(INPUT_EXCEL)
ws = wb[SHEET_NAME]

# === Add headers if not already present ===
headers = ['Client IP', 'abuse_confidence %','total_Reports', 'last_reported', 'city', 'country', 'domain']
if ws.max_column < len(headers):
    for col, header in enumerate(headers, start=1):
        ws.cell(row=1, column=col, value=header)

# === Iterate over IPs (skip header row) ===
for row in range(2, ws.max_row + 1):
    ip = ws.cell(row=row, column=1).value
    if not ip:
        continue

    print(f"🔍 Checking IP: {ip}")

    try:
        response = requests.get(
            API_URL,
            params={
                'ipAddress': ip,
                'maxAgeInDays': 365
            },
            headers={
                'Accept': 'application/json',
                'Key': API_KEY
            },
            timeout=10
        )

        if response.status_code == 200:
            data = response.json().get('data', {})

            # Fill in values
            ws.cell(row=row, column=2, value=data.get('abuseConfidenceScore'))
            ws.cell(row=row, column=3, value=data.get('lastReportedAt'))
            ws.cell(row=row, column=3, value=data.get('totalReports'))
            ws.cell(row=row, column=4, value=data.get('countryName'))  # AbuseIPDB doesn't return city directly
            ws.cell(row=row, column=5, value=data.get('countryCode'))
            ws.cell(row=row, column=6, value=data.get('domain'))
        else:
            print(f"⚠️ Failed to retrieve IP: {ip} - Status: {response.status_code}")
    except Exception as e:
        print(f"❌ Error checking {ip}: {e}")

# === Save the updated workbook ===
wb.save(INPUT_EXCEL)
print(f"\n✅ Enriched IP data saved to: {INPUT_EXCEL}")
