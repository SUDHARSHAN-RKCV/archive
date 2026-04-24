#app/main/routes.py
import os,json
from flask import Flask, render_template, send_file, request, abort,session
import base64
import logging
from datetime import datetime, timedelta,timezone
from pathlib import Path
from uuid import UUID
import requests
from flask import (
    Blueprint, current_app, jsonify, request, render_template, redirect,
    url_for, flash, abort, send_from_directory
)
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import generate_password_hash, check_password_hash
import fitz  # PyMuPDF
import mammoth
import pandas as pd  
import markdown
import boto3
from sqlalchemy import create_engine,or_, cast, String
from dateutil import parser as dateparser
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from app.models import db
from app.models import User
from app.main.file2data import read_excel_with_flexible_headers, safe_format_dates, load_excel_data, load_vapt_tracker
from app.config import POSTGRES_URI
from app.main.file2data import (
    read_excel_with_flexible_headers,
    safe_format_dates,
    load_excel_data,
    load_vapt_tracker
)
from .forms import CreateUserForm
json_app="application/json"
load_dotenv()

main = Blueprint('main', __name__, template_folder='templates')
from . import bell
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

engine = create_engine(POSTGRES_URI)

SSC_API_KEY = os.getenv("SSC_API_KEY")
DOMAIN = os.getenv("DOMAIN", "").split(",")
utcstamp="%Y-%m-%d  IST"
iststamp = "%Y-%m-%d IST"
landing="main.home"
UM="main.UM"
ALLOWED_EXTENSIONS = {
    'txt': 'text', 'log': 'text', 'md': 'text',
    'jpg': 'image', 'jpeg': 'image', 'png': 'image', 'gif': 'image',
    'pdf': 'pdf', 'docx': 'docx',
    'xlsx': 'excel', 'xls': 'excel',
}
Headers = {
    "Authorization": f"Token {SSC_API_KEY}",
    "Accept": "application/json",
}


SSC_CACHE = {}
SSC_CACHE_TTL = timedelta(hours=24)  # adjust as needed

# ------------------------
# Utility functions
# ------------------------
def get_folder_listing(rel_path):
    base_dir = str(current_app.config['BASE_DIR'])
    abs_path = os.path.normpath(os.path.join(base_dir, rel_path or ""))
    if not abs_path.startswith(base_dir) or not os.path.isdir(abs_path):
        return None
    items = []
    for name in sorted(os.listdir(abs_path)):
        full = os.path.join(abs_path, name)
        items.append({
            'name': name,
            'path': os.path.relpath(full, base_dir).replace("\\", "/"),
            'type': 'directory' if os.path.isdir(full) else 'file'
        })
    return {
        'name': '' if rel_path == '' else os.path.basename(abs_path),
        'path': rel_path or '',
        'type': 'directory',
        'children': items
    }

def normalize_headers(df):
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = [" | ".join([str(c) for c in col if c and str(c) != 'nan']) for col in df.columns]
    else:
        df = df.copy()
        df.columns = [str(c) for c in df.columns]
    return df

def format_dates_dynamic(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert any column whose (normalized) name contains "date" into dd-MMM-yy.
    If parsing fails for a cell, preserve the original value (or blank) instead
    of producing NaN. Finally, replace any remaining NaN with empty string.
    """
    def normalize(col):
        """Convert tuple or string column names to a single lowercase string."""
        if isinstance(col, tuple):
            return "_".join(str(c) for c in col if c)
        return str(col)

    new_df = df.copy()

    for col in df.columns:
        col_str = normalize(col).lower()
        if "date" in col_str:
            orig = df[col]
            # try to parse
            parsed = pd.to_datetime(orig, format="%d/%m/%Y", errors="coerce")


            formatted = parsed.dt.strftime("%d-%b-%y")

            # fallback: preserve original non-null values (as string), else blank
            fallback = orig.where(orig.notna(), "")
            # ensure fallback is string (but keep actual text if present)
            fallback = fallback.astype(str)

            # use formatted where parsing succeeded, else original/fallback
            final = formatted.where(parsed.notna(), fallback)

            # replace literal 'nan' strings with empty string (just in case)
            final = final.replace("nan", "")

            new_df[col] = final

    # Replace any remaining NaN/NaT in the dataframe with empty string
    new_df = new_df.where(new_df.notna(), "")

    return new_df

def fetch_security_scorecard(domain: str):
    """Fetch SSC data for a single domain with TTL cache."""
    
    IST = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(IST)
    iststamp = "%Y-%m-%d IST"
    print(now,domain)
    # cache hit

    cached = SSC_CACHE.get(domain)
    

    if cached:
        cached_time = cached["fetched_at"]
        if now - cached_time < SSC_CACHE_TTL:
            return cached["data"]

    # cache miss or expired → fetch
    try:
        url = f"https://api.securityscorecard.io/companies/{domain}"
        response = requests.get(
            url,
            headers={
                "Authorization": f"Token {SSC_API_KEY}",
                "Accept": "application/json",
            },
            timeout=10,
        )
        response.raise_for_status()
        payload = response.json()

        data = {
            "domain": domain,
            "score": payload.get("score"),
            "grade": payload.get("grade"),
            "grade_url": payload.get("grade_url"),
            "report_url": payload.get("profile", {}).get("url", "#"),
            "last_fetched": now.strftime(iststamp),
            "cached_at": now.strftime(iststamp),
        }

        SSC_CACHE[domain] = {
            "fetched_at": now,
            "data": data,
        }

        return data

    except Exception as e:
        current_app.logger.error(f"SSC fetch failed for {domain}: {e}")

        # fallback to stale cache if available
        if cached:
            return cached["data"]

        return {
            "domain": domain,
            "score": "N/A",
            "grade": None,
            "grade_url": None,
            "report_url": "#",
            "last_fetched": now.strftime(iststamp),
            "error": str(e),
        }


# ------------------------
# Context processors
# ------------------------

def parse_excel(file_path):
    try:
        df = pd.read_excel(file_path, engine="openpyxl")

        # Ensure headers exist
        if df.columns.isnull().any():
            # Fallback: take first row as header
            df.columns = df.iloc[0]
            df = df[1:]

        # Clean headers (strip whitespace, make strings)
        df.columns = [str(col).strip() for col in df.columns]

        return df
    except Exception as e:
        print(f"[ERROR] Excel parsing failed: {e}")
        return pd.DataFrame()

# ------------------------
# UI Routes
# ------------------------
def fetch_ssc_data(domains: list[str]) -> dict:
    """Fetch SecurityScorecard data for multiple domains."""
    results = {}
    for domain in domains:
        results[domain] = fetch_security_scorecard(domain)
    return results


# ------------------------
# Home Route
# ------------------------
@main.route("/", methods=["GET"])
def home():
    #print('current_user:', current_user.user_id)
    
    base_path = Path(__file__).resolve().parents[3] / "source" / "ui"

    # SSC data
    try:
        ssc_all_data = fetch_ssc_data(DOMAIN)
    except Exception:
        current_app.logger.exception("SSC bulk fetch failed")
        ssc_all_data = {}

    ssc_last_fetched = None
    if ssc_all_data:
        first_domain = next(iter(ssc_all_data.values()))
        ssc_last_fetched = first_domain.get("last_fetched")
    # VAPT tracker
    vapt_img_dir = base_path / "vapt-img"
    current_year = str(datetime.now().year)

    vapt_images = []
    selected_vapt = None
    vapt_last_modified = None

    if vapt_img_dir.exists():
        vapt_images = sorted(
            [
                f.name
                for f in vapt_img_dir.iterdir()
                if f.is_file() and f.suffix.lower() in {".png", ".jpg", ".jpeg"}
            ]
        )

        # prefer current year
        for name in vapt_images:
            if current_year in name:
                selected_vapt = name
                break

        # fallback: newest file
        if not selected_vapt and vapt_images:
            selected_vapt = vapt_images[-1]

        # last modified = selected file's timestamp
        if selected_vapt:
            selected_path = vapt_img_dir / selected_vapt
            vapt_last_modified = format_utc(os.path.getmtime(selected_path))

    
    
    # EC2 patch
    ospatch_path = os.path.join(base_path, "ec2-patch.xlsx")
    excel_data = pd.read_excel(ospatch_path, sheet_name=None)

    os_patch_sheets = {}
    for sheet_name, df in excel_data.items():
        df = format_dates_dynamic(df)
        os_patch_sheets[sheet_name] = df.to_dict(orient="records")

    ospatch_last_modified = format_utc(os.path.getmtime(ospatch_path))

    
    ospatch_last_modified = format_utc(os.path.getmtime(ospatch_path))

    # Projects
    project_path = os.path.join(base_path, "projects.xlsx")
    project_headers, project_records = load_excel_data(project_path)
    project_last_modified = format_utc(os.path.getmtime(project_path))

    # Activities
    activity_path = os.path.join(base_path, "Accomplished_Activities.xlsx")
    activity_headers, activity_records = load_excel_data(activity_path)
    activity_last_modified = format_utc(os.path.getmtime(activity_path))

    return render_template(
        "home.html",
        project_headers=project_headers,
        project_records=project_records,
        project_last_modified=project_last_modified,
        
        activity_headers=activity_headers,
        activity_records=activity_records,
        activity_last_modified=activity_last_modified,
        
        os_patch_sheets=os_patch_sheets,
        ospatch_last_modified=ospatch_last_modified,
        
        vapt_last_modified=vapt_last_modified,
        vapt_images=vapt_images,
        selected_vapt=selected_vapt,

        ssc_all_data=ssc_all_data,
        ssc_last_fetched=ssc_last_fetched,
    )

IST = timezone(timedelta(hours=5, minutes=30))
def format_utc(ts):
    return datetime.fromtimestamp(ts, tz=IST).strftime("%Y-%m-%d IST")

sdrive = Path(__file__).resolve().parents[3] / "source" / "drive"
@main.route('/reports/',methods=["GET"])
@main.route('/reports/<path:path>',methods=["GET"])
@login_required
def reports(path=""):
    abs_path = os.path.join(sdrive, path)
    if not os.path.exists(abs_path):
        abort(404)

    items = []
    for entry in os.scandir(abs_path):
        items.append({
            "name": entry.name,
            "is_dir": entry.is_dir(),
            "rel_path": os.path.relpath(entry.path, sdrive).replace("\\", "/")
        })

    parent_path = os.path.relpath(os.path.dirname(abs_path), sdrive).replace("\\", "/") if path else None

    return render_template("reports.html",
                           items=items,
                           current_path=path,
                           parent_path=parent_path)

@main.route("/view/<path:path>",methods=["GET"])
def view_file(path):
    abs_path = os.path.join(sdrive, path)
    if abs_path.endswith(".pdf") and os.path.exists(abs_path):
        return send_file(abs_path)
    else:
        abort(404)

@main.route('/projects',methods=["GET"])
@login_required
def projects():
    return render_template('projects.html', active_page='projects', current_user=current_user)

@main.route('/changelog',methods=["GET"])
@login_required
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

# ------------------------
# API Routes
# ------------------------
@main.route('/api/tree',methods=["GET"])
@login_required
def api_tree():
    if getattr(current_user, "file_permission", "none") == 'none':
        abort(403)

    dir_path = request.args.get("path", "").strip("/")
    base_path = str(current_app.config['BASE_DIR'])
    target_path = os.path.join(base_path, dir_path)

    target_path = os.path.normpath(target_path)
    if not target_path.startswith(base_path):
        abort(403)

    if not os.path.isdir(target_path):
        return jsonify({'error': 'Directory not found'}), 404

    children = []
    try:
        for entry in sorted(os.listdir(target_path)):
            full_entry = os.path.join(target_path, entry)
            children.append({
                'name': entry,
                'path': os.path.relpath(full_entry, base_path).replace("\\", "/"),
                'type': 'directory' if os.path.isdir(full_entry) else 'file'
            })
    except Exception as e:
        current_app.logger.warning(f"Failed to read directory {target_path}: {e}")

    return jsonify({
        'name': os.path.basename(target_path) if dir_path else '',
        'path': dir_path,
        'type': 'directory',
        'children': children
    })

@main.route('/api/preview',methods=["GET"])
def api_preview():
    rel_path = request.args.get('path', '').replace('\\', '/')
    base_dir = str(current_app.config['BASE_DIR'])
    abs_path = os.path.normpath(os.path.join(base_dir, rel_path))
    if not abs_path.startswith(base_dir) or not os.path.isfile(abs_path):
        return jsonify({'error': 'File not found'}), 404

    ext = os.path.splitext(abs_path)[1].lower().lstrip('.')
    ftype = ALLOWED_EXTENSIONS.get(ext)

    try:
        if ftype == 'text':
            with open(abs_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            return jsonify({'type': 'text', 'content': content})

        elif ftype == 'image':
            with open(abs_path, 'rb') as f:
                b64 = base64.b64encode(f.read()).decode('utf-8')
            return jsonify({'type': 'image', 'content': b64})

        elif ftype == 'pdf':
            doc = fitz.open(abs_path)
            pages = []
            for page in doc:
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                b64 = base64.b64encode(pix.tobytes()).decode('utf-8')
                pages.append(b64)
            return jsonify({'type': 'pdf', 'pages': pages})

        elif ftype == 'docx':
            with open(abs_path, 'rb') as f:
                result = mammoth.convert_to_html(f)
            return jsonify({'type': 'html', 'content': result.value})

        elif ftype == 'excel':
            excel_data = pd.read_excel(abs_path, sheet_name=None)
            sheets_html = {sheet: df.to_html(index=False) for sheet, df in excel_data.items()}
            return jsonify({'type': 'excel', 'sheets': sheets_html})
        else:
            return jsonify({'type': 'unsupported', 'content': 'Preview not available'})

    except Exception as e:
        return jsonify({'error': 'Error during preview: ' + str(e)}), 500

# ------------------------
# File Manager Local
# ------------------------
@main.route('/file-manager/list',methods=["GET"])
@login_required
def list_files():
    if getattr(current_user, "file_permission", "none") == 'none':
        abort(403)

    # Relative dir inside BASE_DIR
    dir_path = request.args.get("dir", "").strip("/")
    base_path = str(current_app.config['BASE_DIR'])
    target_path = os.path.join(base_path, dir_path)

    # Security check
    target_path = os.path.normpath(target_path)
    if not target_path.startswith(base_path):
        abort(403)

    if not os.path.isdir(target_path):
        return jsonify({'error': 'Directory not found'}), 404

    children = []
    try:
        for entry in sorted(os.listdir(target_path)):
            full_entry = os.path.join(target_path, entry)
            children.append({
                'name': entry,
                'path': os.path.relpath(full_entry, base_path).replace("\\", "/"),
                'type': 'directory' if os.path.isdir(full_entry) else 'file'
            })
    except Exception as e:
        current_app.logger.warning(f"Failed to read directory {target_path}: {e}")

    return jsonify({
        'name': os.path.basename(target_path) if dir_path else '',
        'path': dir_path,
        'type': 'directory',
        'children': children
    })

@main.route('/file-manager/upload/local', methods=['POST'])
@login_required
def upload_local_file():
    if current_user.file_permission not in ['view', 'write']:
        abort(403)

    file = request.files.get('file')
    dir_path = request.form.get('dir', '')
    safe_path = os.path.normpath(dir_path).lstrip(os.sep)
    target_dir = os.path.join(str(current_app.config['BASE_DIR']), safe_path)

    os.makedirs(target_dir, exist_ok=True)
    if file:
        save_path = os.path.join(target_dir, file.filename)
        file.save(save_path)
        return jsonify({"message": "Uploaded"}), 200
    return jsonify({"error": "No file provided"}), 400


@main.route('/file-manager/edit/local/<path:filename>', methods=["POST"])
@login_required
def edit_local_file(filename):
    if current_user.file_permission not in ['write', 'admin']:
        abort(403)
    content = request.form.get("content")
    try:
        full_path = os.path.join(str(current_app.config['BASE_DIR']), filename)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)
        return jsonify({"message": "Saved"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@main.route('/file-manager/delete/local/<path:filepath>', methods=['DELETE'])
@login_required
def delete_local_file(filepath):
    if current_user.file_permission != 'write':
        abort(403)

    safe_path = os.path.normpath(filepath).lstrip(os.sep)
    target = os.path.join(str(current_app.config['BASE_DIR']), safe_path)

    if not os.path.isfile(target):
        return jsonify({"error": "File not found."}), 404

    try:
        os.remove(target)
        return jsonify({"message": "Deleted."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@main.route("/data/<path:filename>",methods=["GET"])
def data_files(filename):
    base_dir = Path(__file__).resolve().parents[3] / "source" / "ui"
    return send_from_directory(base_dir, filename)

@main.route('/file-manager/download/local/<path:filename>',methods=["GET"])
@login_required
def download_local_file(filename):
    if current_user.file_permission not in ['basic', 'view', 'write']:
        abort(403)

    safe_path = os.path.normpath(filename).lstrip(os.sep)
    file_path = os.path.join(str(current_app.config['BASE_DIR']), safe_path)
    directory = os.path.dirname(file_path)
    file_only = os.path.basename(file_path)

    if not os.path.isfile(file_path):
        abort(404)
    return send_from_directory(directory, file_only, as_attachment=True)

@main.route('/file-manager/preview/local/<path:filepath>',methods=["GET"])
@login_required
def preview_local_file(filepath):
    safe_path = os.path.normpath(filepath).lstrip(os.sep)
    preview_path = os.path.join(str(current_app.config['BASE_DIR']), safe_path)

    if not os.path.isfile(preview_path):
        return "File not found", 404

    try:
        with open(preview_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    except Exception as e:
        return f"Error previewing file: {e}", 500


# ------------------------
# Auth Routes
# ------------------------
@main.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return '', 204
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            
            flash('Logged in successfully.', 'success')
            return redirect(url_for(landing))
        else:
            flash('Invalid email or password.', 'danger')
    return render_template('user/login.html')


@main.route('/logout',methods=["GET"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for(landing))


@main.route('/settings', methods=['GET', 'POST'])
@login_required
def user_settings():
    if request.method == 'POST':
        theme = request.form.get('theme', 'system')
        current_user.theme = theme
        db.session.commit()
        flash('Settings updated.', 'success')
        return redirect(url_for('main.user_settings'))
    return render_template('user/settings.html', current_user=current_user)

# ------------------------
# Password Reset
# ------------------------
RESET_PASSWORD_FORM_TEMPLATE = 'user/reset_password_form.html'


@main.route('/reset-password-form', methods=['GET', 'POST'])
def reset_password_form():
    return render_template(RESET_PASSWORD_FORM_TEMPLATE, email='')


@main.route('/reset-password', methods=['GET', 'POST'])
@main.route('/forgot-password', methods=['GET', 'POST'])
def reset_password_form_handler():
    email = request.form.get('email')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')

    if not email:
        flash("Email is required.", "danger")
        return redirect(url_for('main.reset_password_form'))

    user = User.query.filter_by(email=email).first()
    if not user:
        flash("User does not exist.", "danger")
        return redirect(url_for('main.reset_password_form'))

    if not new_password or len(new_password) < 8:
        flash("Password must be at least 8 characters long.", "danger")
        return render_template(RESET_PASSWORD_FORM_TEMPLATE, email=email)

    if new_password != confirm_password:
        flash("Passwords do not match.", "danger")
        return render_template(RESET_PASSWORD_FORM_TEMPLATE, email=email)

    user.password = generate_password_hash(new_password)
    db.session.commit()
    flash("Password has been reset successfully. Please log in.", "success")
    return redirect(url_for('main.login'))


# ------------------------
# Admin User Management
# ------------------------

@main.route('/UM', methods=["GET"])
@login_required
def user_management():
    if current_user.role.lower() != 'admin':
        abort(403)

    page = request.args.get("page", 1, type=int)
    search = request.args.get("search", "", type=str)
    role = request.args.get("role", "", type=str)

    per_page = 50
    query = User.query

    # 🔎 Search filter
    if search:
        query = query.filter(
            or_(
                User.email.ilike(f"%{search}%"),
                User.role.ilike(f"%{search}%"),
                cast(User.user_id, String).ilike(f"%{search}%")
            )
        )

    # 🎭 Role filter
    if role:
        query = query.filter(User.role == role)

    query = query.order_by(User.user_created_on.desc())

    users = query.paginate(page=page, per_page=per_page, error_out=False)

    return render_template(
        "user/UM.html",
        users=users.items,
        pagination=users,
        active_page='UM'
    )


@main.route('/defadmin',methods=["GET"])
def defadmin():
    return redirect(url_for('main.user_management'))


@main.route('/create', methods=['POST'])
@login_required
def create_user_post():
    if current_user.role.lower() != 'admin':
        abort(403)
    email = request.form['email']
    password = request.form['password']
    role = request.form['role'].upper()
    file_permission = request.form.get('file_permission', 'none')
    hashed_password = generate_password_hash(password)
    new_user = User(email=email, password=hashed_password, role=role, is_active=True, file_permission=file_permission)
    db.session.add(new_user)
    db.session.commit()
    flash("User created successfully", "success")
    return redirect(url_for('main.user_management'))


@main.route('/<uuid:user_id>/edit', methods=['POST'])
@login_required
def edit_user(user_id: UUID):
    if current_user.role.lower() != 'admin':
        abort(403)
    user = User.query.get_or_404(user_id)
    user.role = request.form['role'].upper()
    user.is_active = 'is_active' in request.form
    user.file_permission = request.form.get('file_permission', 'none')
    db.session.commit()
    flash('User updated successfully', 'success')
    return redirect(url_for('main.user_management'))


@main.route('/<uuid:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id: UUID):
    if current_user.role.lower() != 'admin':
        abort(403)
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    flash('User deleted successfully', 'success')
    return redirect(url_for('main.user_management'))


@main.route('/<uuid:user_id>/toggle', methods=['POST'])
@login_required
def toggle_user_status(user_id: UUID):
    if current_user.role.lower() != 'admin':
        abort(403)
    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    db.session.commit()
    flash('User status toggled', 'info')
    return redirect(url_for('main.user_management'))


@main.route('/<uuid:user_id>/reset_password', methods=['POST'])
@login_required
def admin_reset_password(user_id: UUID):
    if current_user.role.lower() != 'admin':
        abort(403)
    user = User.query.get_or_404(user_id)
    new_password = request.form.get('new_password')
    if not new_password:
        flash("Password cannot be empty.", "danger")
        return redirect(url_for('main.user_management'))
    user.password = generate_password_hash(new_password)
    db.session.commit()
    flash("Password has been reset successfully.", "warning")
    return redirect(url_for('main.user_management'))


@main.route('/create_user', methods=['GET', 'POST'])
def create_user():
    form = CreateUserForm()
    if form.validate_on_submit():
        new_user = User(
            role='admin',
            email=form.email.data,
            password=generate_password_hash(form.password.data)
        )
        db.session.add(new_user)
        db.session.commit()
        flash('User created successfully!', 'success')
        return redirect(url_for('main.defadmin'))
    return render_template('user/create_user.html', form=form)


# ------------------------
# Misc / Reports
# ------------------------
@main.route('/full-reports/<domain>',methods=["GET"])
@login_required
def full_reports(domain):

    print(f"Fetching full report for domain: {domain}")
    try:
        url = f"https://api.securityscorecard.io/companies/{domain}/"
        response = requests.get(url, headers=Headers, timeout=10)
        response.raise_for_status()

        data = response.json()
        factors = data.get("factors", [])

        # ✅ Log what came back for inspection
        current_app.logger.info(f"SSC factors for {domain}: {factors}")

        # Pass raw factors directly, but still make sure it’s iterable
        entries = []
        for factor in factors:
            # keep all keys, but guarantee these exist
            entry = {
                "name": factor.get("name", "Unknown"),
                "score": factor.get("score", "N/A"),
                "grade_url": factor.get("grade_url"),
                "issue_summary": factor.get("issue_summary", []),
                # 🔑 add the rest of raw factor keys so template can use them if needed
                **factor
            }
            entries.append(entry)

        return render_template("full_report.html", domain=domain, entries=entries)

    except Exception as e:
        current_app.logger.error(f"Full report fetch failed for {domain}: {e}")
        return f"Error fetching full report for {domain}: {str(e)}", 500




@main.route('/full-report/<domain>',methods=["GET"])
@login_required
def full_report(domain):
    DOMAIN=domain
    url = f"https://api.securityscorecard.io/companies/{DOMAIN}/factors/"
    response = requests.get(url, headers=Headers)
    if response.status_code == 200:
        data = response.json()
        return render_template("full_report.html", domain=DOMAIN, entries=data.get("entries", []))
    return f"Error fetching full report: {response.status_code}<br>{response.text}"


@main.route('/tools',methods=["GET"])
def tools():

    return render_template('tools.html', active_page='tools', current_user=current_user)

@main.route('/dashboard',methods=["GET"])
def dashboard():
    
    urls_str = os.getenv("DASHBOARD_URLS", "[]")  # default empty list
    try:
        dashboard_urls = json.loads(urls_str)
    except json.JSONDecodeError:
        dashboard_urls = []
    
    return render_template(
        'dashboard.html',
        dashboards=dashboard_urls,
        active_page='dashboard',
        current_user=current_user
    )

@main.route('/reports/vapt',methods=["GET"])
def vapt():
    return redirect(url_for(landing))

@main.route("/maintenance",methods=["GET"])
def maintenance():
    return redirect(url_for(landing))


@main.route("/health", methods=["GET"])
def health_ui():
    return render_template("health.html")