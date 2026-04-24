from datetime import datetime
from flask import abort, render_template, Blueprint
from flask_login import current_user, login_required,logout_user,login_user
from flask import render_template, redirect, url_for, flash, request
from . import main
import email_validator
from .forms import CreateUserForm
from app.models import User  # adjust the import path as needed
from app import db  # adjust if you have a different db instance
from werkzeug.security import generate_password_hash, check_password_hash  
import pandas as pd
from flask import render_template, Blueprint
import os 
import openpyxl
import requests

main = Blueprint('main', __name__, template_folder='templates')
# Set your API key here
API_KEY = "KnLeVXkXWIGdQUVCHDhgpSOQ0ixU"
HEADERS = {
    "Authorization": f"Token {API_KEY}",
    "Content-Type": "application/json"
}

# Your main domain/identifier
DOMAIN = "scipher.io"
@main.route('/')
def home():
    
    base_path = os.path.join('app','static', 'sources')
    print(base_path)
    # Card 1: Sales Chart
    sales_df = pd.read_excel(os.path.join(base_path, 'sales_stats.xlsx'))
    sales_labels = sales_df['Month'].tolist()
    sales_values = sales_df['Sales'].tolist()

    # Card 2: Current Activity (Assume columns: Task, Member, Deadline)
    activity_df = pd.read_excel(os.path.join(base_path, 'current_activity.xlsx'))
    activity_list = activity_df.to_dict(orient='records')

    # Card 3: Roadmap (Assume column: Milestone)
    roadmap_df = pd.read_excel(os.path.join(base_path, 'roadmap.xlsx'))
    #roadmap_items = roadmap_df['Milestone'].tolist()
    roadmap_items = roadmap_df.to_dict(orient='records')

    # Card 4: Projects (Assume columns: Project, Team Lead, Status)
    projects_df = pd.read_excel(os.path.join(base_path, 'projects.xlsx'))
    project_records = projects_df.to_dict(orient='records')

    return render_template(
        'home.html',
        labels=sales_labels,
        values=sales_values,
        activity_list=activity_list,
        roadmap_items=roadmap_items,
        project_records=project_records
    )


@main.route('/projects')
@login_required
def projects():
    return render_template('projects.html', active_page='projects', current_user=current_user)

@main.route('/admin')
@login_required
def admin():
    return render_template('admin.html', active_page='admin', current_user=current_user)

@main.route('/reports')
@login_required
def reports():
    return render_template('reports.html', active_page='reports', current_user=current_user)

@main.route('/tools')
@login_required
def tools():
    return render_template('tools.html', active_page='tools', current_user=current_user)

@main.route('/user/settings')
@login_required
def user_settings():
    return render_template('user/settings.html', active_page='settings', current_user=current_user)

@main.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        # Already logged in: render nothing or redirect (your choice)
        return '', 204  # No Content (blank)
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        print(f"User fetched from database: {user}")
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash('Logged in successfully.', 'success')
            return redirect(url_for('main.home'))
        else:
            flash('Invalid email or password.', 'danger')
    return render_template('user/login.html')

@main.route('/logout')
@login_required
def logout():
    print("Logging out user:", current_user.email)
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('main.home'))

@main.route('/user/UM')
def UM():
    if current_user.role != 'admin':
        abort(403)  # Forbidden
    return render_template('user/UM.html', active_page='UM', current_user=current_user)


@main.route('/defadmin')
def defadmin():
    return render_template('user/UM.html')

@main.route('/create_user', methods=['GET', 'POST'])
def create_user():
    form = CreateUserForm()
    if form.validate_on_submit():
        # Create a new user instance
        now = datetime.now()
        datetime_string = now.strftime('%Y-%m-%d %H:%M:%S')

        new_user = User(
            #user_id='1',
            role='admin',
            email=form.email.data,
            password=generate_password_hash(form.password.data)
            #user_created_on="2025-05-03 14:30:00",  # or use form data if available
            #last_modified_on=datetime_string,  # or use form data if available

                # ideally hash this!
        )
        db.session.add(new_user)
        db.session.commit()
        flash('User created successfully!', 'success')
        return redirect(url_for('main.defadmin'))  # or any other route

    return render_template('user/create_user.html', form=form)

@main.route('/full-report')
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

# testing route to check if the app is running
@main.route('/skeleton')

def skeleton():
    return render_template('skeleton.html')