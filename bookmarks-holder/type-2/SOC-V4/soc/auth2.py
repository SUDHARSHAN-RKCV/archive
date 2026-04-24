import datetime
import hashlib
from tokenize import StringPrefix
from sqlalchemy import false
import werkzeug.exceptions
from werkzeug.exceptions import HTTPException
from datetime import date
import secrets
from webbrowser import get
from flask import Flask, Blueprint, Request, redirect, render_template, request, url_for, flash, logging, g, session
from numpy import append
from soc.models import srcip, userd, tracker
from soc import db, views
import soc
import bcrypt
import base64
import json
import requests
import pandas as pd
from flask_login import current_user, logout_user, UserMixin, login_user, login_required, LoginManager
login_manager = LoginManager()
login_manager.login_view = 'auth.login'

auth = Blueprint('auth', __name__)
soc.secret_key = 'apq9whqp9a8he0y8rq'
hasher = bcrypt.gensalt()


@auth.route("/login", methods=['GET', 'POST'])
def login():
    # Output message if something goes wrong...
    msg = ''
    # Check if "username" and "password" POST requests exist (user submitted form)
    if request.method == 'POST':
        # Create variables for easy access
        username = request.form['username']
        passr = request.form['password']
        pwd = ""
        # Check if account exists
        cursor = db.session.connection()
        # get user pass hash
        pwsd = pd.DataFrame(cursor.execute(
            f"SELECT paswd FROM userd WHERE username = '{username}'"))
        for i in pwsd.values:
            pwd = str(i)
        # fetch user id
        id = pd.DataFrame(cursor.execute(
            f"SELECT id FROM userd WHERE username = '{username}'"))
        for k in id.values:
            ids = int(k)
        if pwsd.empty:
            msg = "Incorrect username/password!"
            return render_template("login.html", msg=msg)
        else:
            roles = pd.DataFrame(cursor.execute(
                f"SELECT u_role FROM userd WHERE username = '{username}'"))
            for r in roles.values:
                rs1 = str(r)
                rs = rs1.replace("['", "").replace("']", "")
        # validadate user pass hash from db
            enpassr = bytes(passr, encoding='utf8')
            # pwder = (pwd.replace('["b', '').replace('"]', '')).replace("'", "")
            pwder = pwd
            pwdr2 = bytes(pwd, encoding='utf8')
            pwdr = pwdr2
            print(enpassr, pwdr)
            if bcrypt.hashpw(pwsd, pwdr):
                print(enpassr, pwdr)
                # Create session data, we can access this data in other routes
                session['loggedin'] = True
                session['id'] = ids
                session['username'] = username
                session['role'] = rs
                print('password match')
                db.session.close()
                print(session['role'])
                # Redirect to home page
                return redirect(url_for('views.home'))
            else:
                db.session.close()
                # Account doesnt exist or username/password incorrect
                msg = 'Incorrect username/password!'
                return render_template("login.html", msg)
    # Show the login form with message (if any)
    return render_template('login.html')
