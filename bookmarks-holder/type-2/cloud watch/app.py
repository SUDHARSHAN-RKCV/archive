from flask import Flask, render_template
import boto3
import json
from datetime import datetime, timedelta

app = Flask(__name__)

# Initialize the Boto3 client for CloudWatch Logs
cloudwatch_logs = boto3.client('logs', region_name='us-east-1')  # Replace with your region

# List of log groups and streams for each Web ACL
ACL_LOG_GROUPS = [
    '/aws/waf/webacl/fx-waf-prod', 
    '/aws/waf/webacl/prod-scipher-external-api-waf',
    '/aws/waf/webacl/rx-waf-prod',
    '/aws/waf/webacl/vx-waf-prod',
]

ACL_LOG_STREAMS = [
    'your-log-stream-1', 
    'your-log-stream-2',
    'your-log-stream-3',
    'your-log-stream-4',
    'your-log-stream-5',
]

# Route to fetch WAF logs
@app.route('/')
def index():
    # Define the time window to query logs (last 1 hour)
    end_time = int(datetime.utcnow().timestamp() * 1000)  # current time in milliseconds
    start_time = end_time - (60 * 60 * 1000)  # 1 hour before

    all_log_data = []

    # Loop through each ACL's log group and stream
    for log_group, log_stream in zip(ACL_LOG_GROUPS, ACL_LOG_STREAMS):
        try:
            # Query CloudWatch Logs to fetch WAF logs for each ACL
            response = cloudwatch_logs.filter_log_events(
                logGroupName=log_group,
                logStreamNames=[log_stream],
                startTime=start_time,
                endTime=end_time,
                filterPattern='',
            )

            # Parse and filter the log events
            events = response.get('events', [])
            log_data = []

            for event in events:
                message = event['message']
                # Assuming the log is in JSON format, parse it
                try:
                    log_entry = json.loads(message)
                    if log_entry.get('action') and log_entry.get('sourceIP'):
                        log_data.append({
                            'action': log_entry['action'],  # 'ALLOW', 'BLOCK', 'CAPTCHA'
                            'source_ip': log_entry['sourceIP'],
                            'client_ip': log_entry['clientIP'],
                            'timestamp': datetime.utcfromtimestamp(event['timestamp'] / 1000).strftime('%Y-%m-%d %H:%M:%S'),
                            'resource': log_entry.get('resource', 'Unknown'),
                            'acl_name': log_group.split('/')[-1]  # Extract ACL name from log group
                        })
                except Exception as e:
                    print(f"Error parsing log entry: {e}")
                    continue

            all_log_data.extend(log_data)  # Add the fetched log data from this ACL to the all logs list

        except Exception as e:
            print(f"Error fetching logs from {log_group}: {e}")
            continue

    return render_template('index.html', log_data=all_log_data)

if __name__ == '__main__':
    app.run(debug=True)
