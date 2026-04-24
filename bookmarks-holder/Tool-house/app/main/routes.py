# routes.py
from datetime import datetime
from flask import abort, render_template, render_template_string, Blueprint, jsonify, redirect, url_for, request, current_app
from . import main
import os
import markdown
import logging
from dotenv import load_dotenv
import pandas as pd


main = Blueprint('main', __name__, template_folder='templates')
load_dotenv()

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

@main.before_request
def detect_sql_injection():
    suspicious_patterns = ["'", "\"", ";", "--", "/*", "*/", "xp_"]
    request_data = ""
    if request.query_string:
        request_data += request.query_string.decode()
    if request.form:
        request_data += str(request.form)
    if request.path:
        request_data += request.path

    lower_data = request_data.lower()
    for pattern in suspicious_patterns:
        if pattern in lower_data:
            logger.warning(f"Potential injection attempt detected: pattern={pattern} path={request.path} data={request_data}")
            # Optionally: block request
            # abort(403)
            break

@main.app_errorhandler(400)
def bad_request(error):
    return render_template('errors/400.html'), 400

@main.app_errorhandler(401)
def unauthorized(error):
    return render_template('errors/401.html'), 401

@main.app_errorhandler(403)
def forbidden(error):
    return render_template('errors/403.html'), 403

@main.app_errorhandler(404)
def page_not_found(error):
    return render_template('errors/404.html'), 404

@main.app_errorhandler(405)
def method_not_allowed(error):
    return render_template('errors/405.html'), 405

@main.app_errorhandler(500)
def internal_server_error(error):
    return render_template('errors/500.html'), 500

@main.app_errorhandler(502)
def bad_gateway(error):
    return render_template('errors/502.html'), 502

@main.app_errorhandler(503)
def service_unavailable(error):
    return render_template('errors/503.html'), 503

def clean(val):
    return str(val).strip() if pd.notna(val) else ""

@main.route('/changelog')
def changelog():
    changelog_path = os.path.join(current_app.root_path, '..', 'changelog.md')
    try:
        with open(changelog_path, 'r', encoding='utf-8') as file:
            md_content = file.read()
            html_content = markdown.markdown(md_content, extensions=['fenced_code', 'tables'])
    except Exception as e:
        current_app.logger.error(f"Failed to load changelog: {e}")
        html_content = "<p><strong>Error loading changelog.</strong></p>"

    return render_template('changelog.html', changelog_html=html_content, active_page="changelog")


@main.route('/')
def home():
    try:
        buttons = load_buttons_from_sheet("home")
    except Exception as e:
        current_app.logger.error(f"Failed to load home sheet: {e}")
        buttons = []

    return render_template("home.html", home_buttons=buttons)

@main.route('/<page>')
def dynamic_page(page):
    try:
        excel_path = os.path.join(current_app.root_path, 'static', 'sources', 'Bookmark.xlsx')
        sheet_names = pd.ExcelFile(excel_path).sheet_names
        sheet_names = [s.lower() for s in sheet_names]


        if page.lower() == "home" or page.lower() not in sheet_names:
            return render_template('errors/404.html'), 404

        buttons = load_buttons_from_sheet(page.capitalize())
        return render_template("generic_page.html", page=page, buttons=buttons)
    except Exception as e:
        current_app.logger.error(f"Failed to load dynamic page {page}: {e}")
        return render_template("errors/500.html"), 500


def load_buttons_from_sheet(sheet_name):
    try:
        excel_path = os.path.join(current_app.root_path, 'static', 'sources', 'Bookmark.xlsx')
        xls = pd.ExcelFile(excel_path)

        # Match sheet name case-insensitively
        matched_name = next((s for s in xls.sheet_names if s.lower() == sheet_name.lower()), None)
        if not matched_name:
            current_app.logger.warning(f"Sheet '{sheet_name}' not found.")
            return []

        df = xls.parse(matched_name)
        df.columns = df.columns.str.strip()  # clean header spaces

        buttons = []
        for _, row in df.iterrows():
            
            label = row.get("Label", "").strip()
            route = row.get("Route", "").strip()
            r_type = row.get("R-type", "href").strip().lower()
            image_file = row.get("image", "")
            image_file = str(image_file).strip() if pd.notna(image_file) else ""
            image_path = os.path.join(current_app.root_path, 'static', 'images', 'logos', image_file)
            if not image_file or not os.path.exists(image_path):
                image_file = "default.png"
            disabled = str(row.get("diasbled", "False")).strip().lower() == "true"

            btn = {
                "label": label,
                "icon": url_for('static', filename=f'images/logos/{image_file}'), 
                "icon_type": "image",
                "disabled": disabled,
            }

            if r_type == "url":
                btn["url"] = route
            elif r_type == "href":
                btn["href"] = f"/{route}"
            buttons.append(btn)
        return buttons
    except Exception as e:
        current_app.logger.error(f"Error loading sheet '{sheet_name}': {e}")
        return []

@main.app_context_processor
def inject_sidebar_links():
    try:
        excel_path = os.path.join(current_app.root_path, 'static', 'sources', 'Bookmark.xlsx')
        xls = pd.ExcelFile(excel_path)

        if 'Sidebar' not in xls.sheet_names:
            return {"sidebar_links": []}

        df = xls.parse('Sidebar')
        df.columns = df.columns.str.strip()
        df = df[df['Show'].astype(str).str.lower() == 'true']

        def clean(val):
            return str(val).strip() if pd.notna(val) else ""

        links = []
        for _, row in df.iterrows():
            link = {
                "label": clean(row.get("Label")),
                "route": clean(row.get("Route")).lower(),
                "parent": clean(row.get("Parent")),
                "icon": clean(row.get("Icon")) or "fas fa-file"
            }
            links.append(link)

        return {"sidebar_links": links}

    except Exception as e:
        current_app.logger.error(f"Failed to load Sidebar links: {e}")
        return {"sidebar_links": []}


