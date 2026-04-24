from flask import Flask, render_template
import requests

app = Flask(__name__)

@app.route('/')
def display_issues():
    api_key = "KnLeVXkXWIGdQUVCHDhgpSOQ0ixU"
    scorecard_identifier = "Scipher.io"
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json"
    }
    url = f"https://api.securityscorecard.io/companies/{scorecard_identifier}/factors/"

    response = requests.get(url, headers=headers)

    if response.status_code == 200:
        issues_data = response.json()  # Keep it as dict
        
        return render_template("issues.html", entries=issues_data["entries"])

    else:
        return f"Error: {response.status_code}<br>{response.text}"

if __name__ == '__main__':
    app.run(debug=True)
