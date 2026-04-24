import pandas as pd
import requests
import time

ABUSEIPDB_API_KEY = '12e00173b04c5c9ce5f09ab212b864204e0d8e474a56101a10382c60429cb3533ace18bb1b577baa'
EXCEL_FILE = 'pend-ip.xlsx'
SHEET_NAME = '1'  # Change if necessary

def query_abuseipdb(ip):
    url = 'https://api.abuseipdb.com/api/v2/check'
    headers = {
        'Key': ABUSEIPDB_API_KEY,
        'Accept': 'application/json'
    }
    params = {
        'ipAddress': ip,
        'maxAgeInDays': 90
    }

    response = requests.get(url, headers=headers, params=params)
    if response.status_code == 200:
        data = response.json()['data']
        return {
            'abuse_confidence_score': data['abuseConfidenceScore'],
            'isp': data.get('isp', ''),
            'country': data.get('countryCode', ''),
            'total_reports': data.get('totalReports', 0)
        }
    else:
        print(f"Error fetching {ip}: {response.status_code}")
        return {
            'abuse_confidence_score': None,
            'isp': None,
            'countryName': None,
            'total_reports': None
        }

def update_excel_with_abuse_data():
    df = pd.read_excel(EXCEL_FILE, sheet_name=SHEET_NAME)

    for index, row in df.iterrows():
        ip = row['IP Address']
        print(f"Checking IP: {ip}")
        result = query_abuseipdb(ip)
        df.at[index, 'abuse_confidence_score'] = result['abuse_confidence_score']
        df.at[index, 'ISP'] = result['isp']
        df.at[index, 'Country'] = result['countryName']
        df.at[index, 'total_reports'] = result['total_reports']
        time.sleep(1.5)  # Respect rate limiting (1 req/sec)

    df.to_excel(EXCEL_FILE, sheet_name=SHEET_NAME, index=False)
    print("Excel file updated successfully.")

if __name__ == "__main__":
    update_excel_with_abuse_data()
