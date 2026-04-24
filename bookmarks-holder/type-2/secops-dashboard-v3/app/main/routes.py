# app/main/routes.py
import os
import json
import base64
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import boto3
import fitz  # PyMuPDF
import mammoth
import markdown
import pandas as pd
import requests
from dateutil import parser as dateparser
from dotenv import load_dotenv
from flask import (
    Blueprint, abort, current_app, flash, jsonify, redirect,
    render_template, request, send_file, send_from_directory,
    session, url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import cast, create_engine, or_, String
from werkzeug.security import check_password_hash, generate_password_hash
from zoneinfo import ZoneInfo

from app.config import POSTGRES_URI
from app.main.file2data import (
    load_excel_data,
    load_vapt_tracker,
    read_excel_with_flexible_headers,
    safe_format_dates,
)
from app.models import db, User
from .forms import CreateUserForm
#from config import c

# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------
load_dotenv()

main = Blueprint("main", __name__, template_folder="templates")

from . import bell  # noqa: E402  (must follow blueprint creation)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# ---------------------------------------------------------------------------
# Constants & singletons
# ---------------------------------------------------------------------------
engine = create_engine(POSTGRES_URI)

SSC_API_KEY = os.getenv("SSC_API_KEY")
DOMAIN: list[str] = os.getenv("DOMAIN", "").split(",")

IST = timezone(timedelta(hours=5, minutes=30))
IST_STAMP = "%Y-%m-%d IST"

LANDING = "main.home"
UM = "main.UM"

RESET_PASSWORD_FORM_TEMPLATE = "user/reset_password_form.html"

ALLOWED_EXTENSIONS: dict[str, str] = {
    "txt": "text", "log": "text", "md": "text",
    "jpg": "image", "jpeg": "image", "png": "image", "gif": "image",
    "pdf": "pdf",
    "docx": "docx",
    "xlsx": "excel", "xls": "excel",
}

SSC_HEADERS = {
    "Authorization": f"Token {SSC_API_KEY}",
    "Accept": "application/json",
}

SSC_CACHE: dict = {}
SSC_CACHE_TTL = timedelta(hours=24)

# Source-data root (shared across routes)
_UI_SOURCE = Path(__file__).resolve().parents[3] / "source" / "ui"
_DRIVE_SOURCE = Path(__file__).resolve().parents[3] / "source" / "drive"


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def format_utc(ts: float) -> str:
    """Format a filesystem timestamp as a human-readable IST date string."""
    return datetime.fromtimestamp(ts, tz=IST).strftime(IST_STAMP)


def normalize_headers(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten MultiIndex columns to a single readable string level."""
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = [
            " | ".join(str(c) for c in col if c and str(c) != "nan")
            for col in df.columns
        ]
    else:
        df = df.copy()
        df.columns = [str(c) for c in df.columns]
    return df


def format_dates_dynamic(df: pd.DataFrame) -> pd.DataFrame:
    """
    For every column whose name contains "date", attempt to parse and reformat
    values to dd-MMM-yy.  Unparseable cells keep their original string value;
    NaN becomes an empty string.
    """
    def _col_key(col) -> str:
        if isinstance(col, tuple):
            return "_".join(str(c) for c in col if c)
        return str(col)

    out = df.copy()
    for col in df.columns:
        if "date" not in _col_key(col).lower():
            continue

        parsed = pd.to_datetime(df[col], format="%d/%m/%Y", errors="coerce")
        formatted = parsed.dt.strftime("%d-%b-%y")
        fallback = df[col].where(df[col].notna(), "").astype(str)

        out[col] = formatted.where(parsed.notna(), fallback).replace("nan", "")

    return out.where(out.notna(), "")


def parse_excel(file_path) -> pd.DataFrame:
    """Read an Excel file, ensuring clean string headers."""
    try:
        df = pd.read_excel(file_path, engine="openpyxl")
        if df.columns.isnull().any():
            df.columns = df.iloc[0]
            df = df[1:]
        df.columns = [str(col).strip() for col in df.columns]
        return df
    except Exception as exc:
        logger.error("Excel parsing failed for %s: %s", file_path, exc)
        return pd.DataFrame()


def get_folder_listing(rel_path: str) -> dict | None:
    """Return a directory-tree dict rooted at BASE_DIR / rel_path."""
    base_dir = str(current_app.config["BASE_DIR"])
    abs_path = os.path.normpath(os.path.join(base_dir, rel_path or ""))
    if not abs_path.startswith(base_dir) or not os.path.isdir(abs_path):
        return None

    items = [
        {
            "name": name,
            "path": os.path.relpath(
                os.path.join(abs_path, name), base_dir
            ).replace("\\", "/"),
            "type": "directory" if os.path.isdir(os.path.join(abs_path, name)) else "file",
        }
        for name in sorted(os.listdir(abs_path))
    ]
    return {
        "name": "" if rel_path == "" else os.path.basename(abs_path),
        "path": rel_path or "",
        "type": "directory",
        "children": items,
    }


def _admin_required():
    """Abort 403 if the current user is not an admin."""
    if current_user.role.lower() != "admin":
        abort(403)


def _safe_file_path(base: str, relative: str) -> str:
    """
    Resolve *relative* inside *base*, raise 403 on path-traversal attempts.
    Returns the absolute path string.
    """
    safe = os.path.normpath(os.path.join(base, relative.lstrip(os.sep)))
    if not safe.startswith(base):
        abort(403)
    return safe


def _list_directory(base_path: str, dir_path: str) -> dict:
    """Return a JSON-serialisable directory listing, guarded against traversal."""
    target = _safe_file_path(base_path, dir_path)
    if not os.path.isdir(target):
        return None  # caller raises 404

    children = []
    try:
        for entry in sorted(os.listdir(target)):
            full = os.path.join(target, entry)
            children.append({
                "name": entry,
                "path": os.path.relpath(full, base_path).replace("\\", "/"),
                "type": "directory" if os.path.isdir(full) else "file",
            })
    except OSError as exc:
        current_app.logger.warning("Cannot read directory %s: %s", target, exc)

    return {
        "name": os.path.basename(target) if dir_path else "",
        "path": dir_path,
        "type": "directory",
        "children": children,
    }


# ---------------------------------------------------------------------------
# Security Scorecard helpers
# ---------------------------------------------------------------------------

def fetch_security_scorecard(domain: str) -> dict:
    """Fetch SSC data for a single domain, with a 24-hour in-memory TTL cache."""
    now = datetime.now(IST)
    cached = SSC_CACHE.get(domain)

    if cached and now - cached["fetched_at"] < SSC_CACHE_TTL:
        return cached["data"]

    try:
        resp = requests.get(
            f"https://api.securityscorecard.io/companies/{domain}",
            headers=SSC_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        payload = resp.json()

        data = {
            "domain": domain,
            "score": payload.get("score"),
            "grade": payload.get("grade"),
            "grade_url": payload.get("grade_url"),
            "report_url": payload.get("profile", {}).get("url", "#"),
            "last_fetched": now.strftime(IST_STAMP),
            "cached_at": now.strftime(IST_STAMP),
        }
        SSC_CACHE[domain] = {"fetched_at": now, "data": data}
        return data

    except Exception as exc:
        current_app.logger.error("SSC fetch failed for %s: %s", domain, exc)
        if cached:
            return cached["data"]
        return {
            "domain": domain,
            "score": "N/A",
            "grade": None,
            "grade_url": None,
            "report_url": "#",
            "last_fetched": now.strftime(IST_STAMP),
            "error": str(exc),
        }


def fetch_ssc_data(domains: list[str]) -> dict:
    """Fetch SecurityScorecard data for multiple domains."""
    return {d: fetch_security_scorecard(d) for d in domains}


# ---------------------------------------------------------------------------
# Home route
# ---------------------------------------------------------------------------

@main.route("/", methods=["GET"])
def home():
    base_path = _UI_SOURCE

    # --- SSC ---
    try:
        ssc_all_data = fetch_ssc_data(DOMAIN)
    except Exception:
        current_app.logger.exception("SSC bulk fetch failed")
        ssc_all_data = {}

    ssc_last_fetched = None
    if ssc_all_data:
        ssc_last_fetched = next(iter(ssc_all_data.values())).get("last_fetched")

    # --- VAPT images ---
    vapt_img_dir = base_path / "vapt-img"
    current_year = str(datetime.now().year)
    vapt_images, selected_vapt, vapt_last_modified = [], None, None

    if vapt_img_dir.exists():
        vapt_images = sorted(
            f.name for f in vapt_img_dir.iterdir()
            if f.is_file() and f.suffix.lower() in {".png", ".jpg", ".jpeg"}
        )
        # Prefer current-year image; fall back to newest
        selected_vapt = next(
            (n for n in vapt_images if current_year in n), None
        ) or (vapt_images[-1] if vapt_images else None)

        if selected_vapt:
            vapt_last_modified = format_utc(
                os.path.getmtime(vapt_img_dir / selected_vapt)
            )

    # --- EC2 OS Patch ---
    ospatch_path = base_path / "ec2-patch.xlsx"
    raw_patch = pd.read_excel(ospatch_path, sheet_name=None)
    os_patch_sheets = {
        sheet: format_dates_dynamic(df).to_dict(orient="records")
        for sheet, df in raw_patch.items()
    }
    ospatch_last_modified = format_utc(os.path.getmtime(ospatch_path))

    # --- Projects ---
    project_path = base_path / "projects.xlsx"
    project_headers, project_records = load_excel_data(project_path)
    project_last_modified = format_utc(os.path.getmtime(project_path))

    # --- Accomplished Activities (all sheets) ---
    activity_path = base_path / "Accomplished_Activities.xlsx"
    raw_activity = pd.read_excel(activity_path, sheet_name=None)
    activity_sheets = {
        sheet: df.where(df.notna(), "").to_dict(orient="records")
        for sheet, df in raw_activity.items()
    }
    activity_last_modified = format_utc(os.path.getmtime(activity_path))

    return render_template(
        "home.html",
        project_headers=project_headers,
        project_records=project_records,
        project_last_modified=project_last_modified,
        activity_sheets=activity_sheets,
        activity_last_modified=activity_last_modified,
        os_patch_sheets=os_patch_sheets,
        ospatch_last_modified=ospatch_last_modified,
        vapt_last_modified=vapt_last_modified,
        vapt_images=vapt_images,
        selected_vapt=selected_vapt,
        ssc_all_data=ssc_all_data,
        ssc_last_fetched=ssc_last_fetched,
    )


# ---------------------------------------------------------------------------
# Reports / File viewer
# ---------------------------------------------------------------------------

@main.route("/reports/", methods=["GET"])
@main.route("/reports/<path:path>", methods=["GET"])
@login_required
def reports(path=""):
    abs_path = _DRIVE_SOURCE / path
    if not abs_path.exists():
        abort(404)

    items = [
        {
            "name": entry.name,
            "is_dir": entry.is_dir(),
            "rel_path": os.path.relpath(entry.path, _DRIVE_SOURCE).replace("\\", "/"),
        }
        for entry in os.scandir(abs_path)
    ]
    parent_path = (
        os.path.relpath(abs_path.parent, _DRIVE_SOURCE).replace("\\", "/")
        if path else None
    )
    return render_template(
        "reports.html", items=items, current_path=path, parent_path=parent_path
    )


@main.route("/view/<path:path>", methods=["GET"])
def view_file(path):
    abs_path = _DRIVE_SOURCE / path
    if abs_path.suffix.lower() == ".pdf" and abs_path.exists():
        return send_file(abs_path)
    abort(404)


@main.route("/data/<path:filename>", methods=["GET"])
def data_files(filename):
    return send_from_directory(_UI_SOURCE, filename)


# ---------------------------------------------------------------------------
# Misc UI routes
# ---------------------------------------------------------------------------

@main.route("/projects", methods=["GET"])
@login_required
def projects():
    return render_template("projects.html", active_page="projects", current_user=current_user)


@main.route("/tools", methods=["GET"])
def tools():
    return render_template("tools.html", active_page="tools", current_user=current_user)


@main.route("/dashboard", methods=["GET"])
def dashboard():
    try:
        dashboard_urls = json.loads(os.getenv("DASHBOARD_URLS", "[]"))
    except json.JSONDecodeError:
        dashboard_urls = []
    return render_template(
        "dashboard.html",
        dashboards=dashboard_urls,
        active_page="dashboard",
        current_user=current_user,
    )


@main.route("/changelog", methods=["GET"])
@login_required
def changelog():
    changelog_path = Path(current_app.root_path) / ".." / "changelog.md"
    try:
        md_content = changelog_path.read_text(encoding="utf-8")
        html_content = markdown.markdown(md_content, extensions=["fenced_code", "tables"])
    except Exception as exc:
        current_app.logger.error("Failed to load changelog: %s", exc)
        html_content = "<p><strong>Error loading changelog.</strong></p>"
    return render_template("changelog.html", changelog_html=html_content, active_page="changelog")


@main.route("/reports/vapt", methods=["GET"])
def vapt():
    return redirect(url_for(LANDING))


@main.route("/maintenance", methods=["GET"])
def maintenance():
    return redirect(url_for(LANDING))


@main.route("/health", methods=["GET"])
def health_ui():
    return render_template("health.html")


# ---------------------------------------------------------------------------
# Security Scorecard report routes
# ---------------------------------------------------------------------------

@main.route("/full-report/<domain>", methods=["GET"])
@login_required
def full_report(domain):
    resp = requests.get(
        f"https://api.securityscorecard.io/companies/{domain}/factors/",
        headers=SSC_HEADERS,
    )
    if resp.status_code == 200:
        data = resp.json()
        return render_template("full_report.html", domain=domain, entries=data.get("entries", []))
    current_app.logger.error("SSC full_report error %s for %s", resp.status_code, domain)
    abort(502)


@main.route("/full-reports/<domain>", methods=["GET"])
@login_required
def full_reports(domain):
    try:
        resp = requests.get(
            f"https://api.securityscorecard.io/companies/{domain}/",
            headers=SSC_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        factors = resp.json().get("factors", [])
        current_app.logger.info("SSC factors for %s: %s", domain, factors)

        entries = [
            {"name": f.get("name", "Unknown"), "score": f.get("score", "N/A"),
             "grade_url": f.get("grade_url"), "issue_summary": f.get("issue_summary", []),
             **f}
            for f in factors
        ]
        return render_template("full_report.html", domain=domain, entries=entries)

    except Exception as exc:
        current_app.logger.error("Full report fetch failed for %s: %s", domain, exc)
        abort(502)


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

@main.route("/api/tree", methods=["GET"])
@login_required
def api_tree():
    if getattr(current_user, "file_permission", "none") == "none":
        abort(403)
    base_path = str(current_app.config["BASE_DIR"])
    dir_path = request.args.get("path", "").strip("/")
    result = _list_directory(base_path, dir_path)
    if result is None:
        return jsonify({"error": "Directory not found"}), 404
    return jsonify(result)


@main.route("/api/preview", methods=["GET"])
def api_preview():
    rel_path = request.args.get("path", "").replace("\\", "/")
    base_dir = str(current_app.config["BASE_DIR"])
    abs_path = os.path.normpath(os.path.join(base_dir, rel_path))

    if not abs_path.startswith(base_dir) or not os.path.isfile(abs_path):
        return jsonify({"error": "File not found"}), 404

    ext = os.path.splitext(abs_path)[1].lower().lstrip(".")
    ftype = ALLOWED_EXTENSIONS.get(ext)

    try:
        if ftype == "text":
            content = Path(abs_path).read_text(encoding="utf-8", errors="ignore")
            return jsonify({"type": "text", "content": content})

        if ftype == "image":
            b64 = base64.b64encode(Path(abs_path).read_bytes()).decode()
            return jsonify({"type": "image", "content": b64})

        if ftype == "pdf":
            doc = fitz.open(abs_path)
            pages = [
                base64.b64encode(
                    page.get_pixmap(matrix=fitz.Matrix(2, 2)).tobytes()
                ).decode()
                for page in doc
            ]
            return jsonify({"type": "pdf", "pages": pages})

        if ftype == "docx":
            with open(abs_path, "rb") as fh:
                result = mammoth.convert_to_html(fh)
            return jsonify({"type": "html", "content": result.value})

        if ftype == "excel":
            sheets_html = {
                sheet: df.to_html(index=False)
                for sheet, df in pd.read_excel(abs_path, sheet_name=None).items()
            }
            return jsonify({"type": "excel", "sheets": sheets_html})

        return jsonify({"type": "unsupported", "content": "Preview not available"})

    except Exception as exc:
        return jsonify({"error": f"Error during preview: {exc}"}), 500


# ---------------------------------------------------------------------------
# File-manager routes
# ---------------------------------------------------------------------------

@main.route("/file-manager/list", methods=["GET"])
@login_required
def list_files():
    if getattr(current_user, "file_permission", "none") == "none":
        abort(403)
    base_path = str(current_app.config["BASE_DIR"])
    dir_path = request.args.get("dir", "").strip("/")
    result = _list_directory(base_path, dir_path)
    if result is None:
        return jsonify({"error": "Directory not found"}), 404
    return jsonify(result)


@main.route("/file-manager/upload/local", methods=["POST"])
@login_required
def upload_local_file():
    if current_user.file_permission not in ("view", "write"):
        abort(403)
    file = request.files.get("file")
    if not file:
        return jsonify({"error": "No file provided"}), 400

    base = str(current_app.config["BASE_DIR"])
    target_dir = _safe_file_path(base, request.form.get("dir", ""))
    os.makedirs(target_dir, exist_ok=True)
    safe_name = os.path.basename(file.filename)  # strip any path components
    if not safe_name:
        return jsonify({"error": "Invalid filename."}), 400
    file.save(os.path.join(target_dir, safe_name))
    return jsonify({"message": "Uploaded"}), 200


@main.route("/file-manager/edit/local/<path:filename>", methods=["POST"])
@login_required
def edit_local_file(filename):
    if current_user.file_permission not in ("write", "admin"):
        abort(403)
    content = request.form.get("content", "")
    try:
        base = str(current_app.config["BASE_DIR"])
        full_path = _safe_file_path(base, filename)  # guard traversal
        Path(full_path).write_text(content, encoding="utf-8")
        return jsonify({"message": "Saved"}), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@main.route("/file-manager/delete/local/<path:filepath>", methods=["DELETE"])
@login_required
def delete_local_file(filepath):
    if current_user.file_permission != "write":
        abort(403)
    base = str(current_app.config["BASE_DIR"])
    target = _safe_file_path(base, filepath)
    if not os.path.isfile(target):
        return jsonify({"error": "File not found."}), 404
    try:
        os.remove(target)
        return jsonify({"message": "Deleted."})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@main.route("/file-manager/download/local/<path:filename>", methods=["GET"])
@login_required
def download_local_file(filename):
    if current_user.file_permission not in ("basic", "view", "write"):
        abort(403)
    base = str(current_app.config["BASE_DIR"])
    file_path = _safe_file_path(base, filename)
    if not os.path.isfile(file_path):
        abort(404)
    return send_from_directory(
        os.path.dirname(file_path), os.path.basename(file_path), as_attachment=True
    )


@main.route("/file-manager/preview/local/<path:filepath>", methods=["GET"])
@login_required
def preview_local_file(filepath):
    base = str(current_app.config["BASE_DIR"])
    preview_path = _safe_file_path(base, filepath)
    if not os.path.isfile(preview_path):
        return "File not found", 404
    try:
        from flask import Response
        text = Path(preview_path).read_text(encoding="utf-8", errors="ignore")
        return Response(text, mimetype="text/plain; charset=utf-8")
    except Exception as exc:
        current_app.logger.error("Preview failed for %s: %s", filepath, exc)
        return "Error previewing file.", 500


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@main.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return "", 204
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash("Logged in successfully.", "success")
            return redirect(url_for(LANDING))
        flash("Invalid email or password.", "danger")
    return render_template("user/login.html")


@main.route("/logout", methods=["GET"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for(LANDING))


@main.route("/settings", methods=["GET", "POST"])
@login_required
def user_settings():
    if request.method == "POST":
        current_user.theme = request.form.get("theme", "system")
        db.session.commit()
        flash("Settings updated.", "success")
        return redirect(url_for("main.user_settings"))
    return render_template("user/settings.html", current_user=current_user)


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------

@main.route("/reset-password-form", methods=["GET", "POST"])
def reset_password_form():
    return render_template(RESET_PASSWORD_FORM_TEMPLATE, email="")


@main.route("/reset-password", methods=["GET", "POST"])
@main.route("/forgot-password", methods=["GET", "POST"])
def reset_password_form_handler():
    email = request.form.get("email")
    new_password = request.form.get("new_password")
    confirm_password = request.form.get("confirm_password")

    if not email:
        flash("Email is required.", "danger")
        return redirect(url_for("main.reset_password_form"))

    user = User.query.filter_by(email=email).first()
    if not user:
        flash("User does not exist.", "danger")
        return redirect(url_for("main.reset_password_form"))

    if not new_password or len(new_password) < 8:
        flash("Password must be at least 8 characters long.", "danger")
        return render_template(RESET_PASSWORD_FORM_TEMPLATE, email=email)

    if new_password != confirm_password:
        flash("Passwords do not match.", "danger")
        return render_template(RESET_PASSWORD_FORM_TEMPLATE, email=email)

    user.password = generate_password_hash(new_password)
    db.session.commit()
    flash("Password has been reset successfully. Please log in.", "success")
    return redirect(url_for("main.login"))


# ---------------------------------------------------------------------------
# Admin — User Management
# ---------------------------------------------------------------------------

@main.route("/UM", methods=["GET"])
@login_required
def user_management():
    _admin_required()

    page = request.args.get("page", 1, type=int)
    search = request.args.get("search", "", type=str)
    role = request.args.get("role", "", type=str)
    per_page = 50

    query = User.query
    if search:
        query = query.filter(
            or_(
                User.email.ilike(f"%{search}%"),
                User.role.ilike(f"%{search}%"),
                cast(User.user_id, String).ilike(f"%{search}%"),
            )
        )
    if role:
        query = query.filter(User.role == role)

    users = query.order_by(User.user_created_on.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return render_template("user/UM.html", users=users.items, pagination=users, active_page="UM")


@main.route("/defadmin", methods=["GET"])
def defadmin():
    return redirect(url_for("main.user_management"))


@main.route("/create", methods=["POST"])
@login_required
def create_user_post():
    _admin_required()
    new_user = User(
        email=request.form["email"],
        password=generate_password_hash(request.form["password"]),
        role=request.form["role"].upper(),
        is_active=True,
        file_permission=request.form.get("file_permission", "none"),
    )
    db.session.add(new_user)
    db.session.commit()
    flash("User created successfully", "success")
    return redirect(url_for("main.user_management"))


@main.route("/<uuid:user_id>/edit", methods=["POST"])
@login_required
def edit_user(user_id: UUID):
    _admin_required()
    user = User.query.get_or_404(user_id)
    user.role = request.form["role"].upper()
    user.is_active = "is_active" in request.form
    user.file_permission = request.form.get("file_permission", "none")
    db.session.commit()
    flash("User updated successfully", "success")
    return redirect(url_for("main.user_management"))


@main.route("/<uuid:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id: UUID):
    _admin_required()
    user = User.query.get_or_404(user_id)
    
    if user.role.upper() == "ADMIN":
        flash("Admin users cannot be deleted.", "danger")
        return redirect(url_for("main.user_management"))
    
    db.session.delete(user)
    db.session.commit()
    flash("User deleted successfully", "success")
    return redirect(url_for("main.user_management"))

@main.route("/<uuid:user_id>/toggle", methods=["POST"])
@login_required
def toggle_user_status(user_id: UUID):
    _admin_required()
    user = User.query.get_or_404(user_id)
    if user.role.upper() == "ADMIN":
        flash("Admin users cannot be Altered.", "danger")
        return redirect(url_for("main.user_management"))
    user.is_active = not user.is_active
    db.session.commit()
    flash("User status toggled", "info")
    return redirect(url_for("main.user_management"))


@main.route("/<uuid:user_id>/reset_password", methods=["POST"])
@login_required
def admin_reset_password(user_id: UUID):
    _admin_required()
    user = User.query.get_or_404(user_id)
    new_password = request.form.get("new_password")
    if not new_password:
        flash("Password cannot be empty.", "danger")
        return redirect(url_for("main.user_management"))
    user.password = generate_password_hash(new_password)
    db.session.commit()
    flash("Password has been reset successfully.", "warning")
    return redirect(url_for("main.user_management"))


@main.route("/create_user", methods=["GET", "POST"])
def create_user():
    form = CreateUserForm()
    if form.validate_on_submit():
        new_user = User(
            role="admin",
            email=form.email.data,
            password=generate_password_hash(form.password.data),
        )
        db.session.add(new_user)
        db.session.commit()
        flash("User created successfully!", "success")
        return redirect(url_for("main.defadmin"))
    return render_template("user/create_user.html", form=form)