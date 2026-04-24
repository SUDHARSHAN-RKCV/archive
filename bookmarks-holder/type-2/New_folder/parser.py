import os
import re
import json
import pandas as pd
from datetime import datetime, time
from pathlib import Path
from typing import Any, Dict
import requests

# CONFIG
LOG_FOLDER = "C:\\Users\\sdnch\\Documents\\workbench\\code-forge\\code-base\\New folder\\logs_downloads\\logs"
OUTPUT_FILE = "log_analysis.xlsx"
ABUSEIPDB_API_KEY = "12e00173b04c5c9ce5f09ab212b864204e0d8e474a56101a10382c60429cb3533ace18bb1b577baa"  # Replace with your actual key
COLUMNS_TO_EXPORT = [
    "timestamp",
    "action",
    "httpRequest.clientIp",
    "httpRequest.host",
    "httpRequest.uri",
    "httpRequest.httpMethod",
    "abuse_confidence",
    "last_reported",
    "city",
    "country",
    "domain",
    "parsed_time"
]

# === Helpers ===
def ensure_log_extensions(log_folder: str):
    for item in Path(log_folder).iterdir():
        if item.is_file() and not item.suffix:
            item.rename(item.with_suffix('.log'))

def flatten_json(y: Dict[str, Any], prefix='') -> Dict[str, Any]:
    out = {}
    for k, v in y.items():
        new_key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(flatten_json(v, new_key))
        else:
            out[new_key] = v
    return out

def convert_timestamp(ts: Any) -> str:
    try:
        ts = int(ts)
        return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts / 1000))
    except Exception:
        return "Invalid"



def detect_log_format(sample_line: str) -> str:
    try:
        json.loads(sample_line)
        return "json"
    except:
        return "text"

def parse_log_line(line: str, log_format: str) -> Dict[str, Any]:
    if log_format == "json":
        try:
            raw_data = json.loads(line)
            flat = flatten_json(raw_data)
            flat["parsed_time"] = convert_timestamp(flat.get("timestamp", "0"))
            return flat
        except Exception as e:
            print(f"Failed to parse JSON: {e}")
    return {}

def parse_logs_to_dataframe(log_folder: str) -> pd.DataFrame:
    all_logs = []
    for log_file in sorted(Path(log_folder).glob("*.log")):
        with open(log_file, 'r') as f:
            log_format = None
            for line in f:
                if not log_format:
                    log_format = detect_log_format(line)
                data = parse_log_line(line.strip(), log_format)
                if data:
                    client_ip = data.get("httpRequest.clientIp")
                    if client_ip:
                        ip_info = get_abuseipdb_data(client_ip)
                        data.update(ip_info)
                    all_logs.append(data)
    df = pd.DataFrame(all_logs)
    df.dropna(subset=['parsed_time'], inplace=True)
    return df

def save_to_excel(df: pd.DataFrame, file_path: str):
    subset = df.reindex(columns=COLUMNS_TO_EXPORT, fill_value='NA')
    subset.to_excel(file_path, index=False)
    print(f"[+] Data written to {file_path}")

# === Main ===
if __name__ == "__main__":
    ensure_log_extensions(LOG_FOLDER)
    df = parse_logs_to_dataframe(LOG_FOLDER)
    save_to_excel(df, OUTPUT_FILE)