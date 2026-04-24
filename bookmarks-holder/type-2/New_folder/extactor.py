import os
import json
from openpyxl import Workbook
import requests
from openpyxl import load_workbook

# === Input directory containing .log files ===
LOG_DIR = './logs_downloads'  # Change to your log directory

# === Output Excel file ===
OUTPUT_EXCEL = 'client_ips.xlsx'

# === Collect unique IPs ===
unique_ips = set()

# === Traverse all .log files in the directory (recursively) ===
for root, _, files in os.walk(LOG_DIR):
    for file in files:
        if file.endswith('.log'):
            log_path = os.path.join(root, file)
            with open(log_path, 'r') as f:
                for line in f:
                    try:
                        log_entry = json.loads(line.strip())
                        client_ip = log_entry.get("httpRequest", {}).get("clientIp")
                        if client_ip:
                            unique_ips.add(client_ip)
                    except json.JSONDecodeError:
                        continue  # Skip malformed lines

# === Write unique IPs to Excel ===
wb = Workbook()
ws = wb.active
ws.title = 'Client IPs'
ws.append(['Client IP'])

for ip in sorted(unique_ips):
    ws.append([ip])

wb.save(OUTPUT_EXCEL)
print(f"\n✅ Extracted {len(unique_ips)} unique client IPs to: {OUTPUT_EXCEL}")

# fetch data from abuse ip db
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
headers = ['Client IP', 'abuse_confidence', 'last_reported', 'city', 'country', 'domain']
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
                'maxAgeInDays': 90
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
