from flask import Flask, render_template
import requests

app = Flask(__name__)

# Set your API key here
API_KEY = "KnLeVXkXWIGdQUVCHDhgpSOQ0ixU"
HEADERS = {
    "Authorization": f"Token {API_KEY}",
    "Content-Type": "application/json"
}

# Your main domain/identifier
DOMAIN = "scipher.io"

@app.route('/')
def main():
    url = f"https://api.securityscorecard.io/companies/{DOMAIN}"
    response = requests.get(url, headers=HEADERS)
    
    if response.status_code == 200:
        data = response.json()
        return render_template(
            "main.html",
            domain=DOMAIN,
            score=data.get("score"),
            grade_url=data.get("grade_url")
        )
    else:
        return f"Error fetching main summary: {response.status_code}<br>{response.text}"

@app.route('/full-report')
def full_report():
    url = f"https://api.securityscorecard.io/companies/{DOMAIN}/factors/"
    response = requests.get(url, headers=HEADERS)
    
    if response.status_code == 200:
        data = response.json()
        return render_template(
            "full_report.html",
            domain=DOMAIN,
            entries=data.get("entries", [])
        )
    else:
        return f"Error fetching full report: {response.status_code}<br>{response.text}"

if __name__ == '__main__':
    app.run(debug=True)
