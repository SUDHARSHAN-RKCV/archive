from ast import If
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
from numpy import append, empty
from soc.models import srcip, userd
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


@auth.before_request
def before_request():
    g.user = None
    if 'username' in session:
        g.user = session['username']


@auth.route("/login", methods=['GET', 'POST'])
def login():
    msg = ''
    if request.method == 'POST':
        username = request.form['username']   # username in form
        userpas = (request.form['password'])  # password in form
        urole = ''                            # user role placeholder from db
        dbhash = pasword = ''                 # password hash db placeholder
        hashed_password = bcrypt.hashpw(
            dbhash.encode('utf8'), bcrypt.gensalt())
        cursor = db.session.connection()
        # get hash from db -> dbhash
        pwssd = (cursor.execute(
            f"SELECT paswd FROM userd WHERE username = '{username}'"))
        for i in pwssd:
            dbhash = str(i)
        if dbhash == '':
            msg = "Incorrect username/password!"  # check for user existance in db
            return render_template("login.html", msg=msg)
        else:
            pwsd = bytes(dbhash, encoding='utf8')
            # pwsd = dbhash
            if dbhash != '':
                # if bcrypt.checkpw(userpas.encode('UTF-8'), hashed_password):
                # get user role from db -> usertype
                rtype = (cursor.execute(
                    f"SELECT u_role FROM userd WHERE username = '{username}'"))
                for u in rtype:
                    urole1 = u
                urole = urole1
                usertypes = str(urole)
                usertype = usertypes.replace("'", "").replace(
                    ',', '').replace("(", "").replace(')', '')
                session['username'] = username
                session['role'] = usertype
                print(session['role'])
                # print("2 ", dbhash, " ", type(dbhash))
                # if bcrypt.hashpw(pwsd, userpass):  # pepper bdhash vs form
                return redirect(url_for('views.home'))
            else:
                msg = "Incorrect Password!"  # check for user existance in db
                return render_template("login.html", msg=msg)
    else:
        return render_template("login.html", msg=msg)


@ auth.route("/logout", methods=['GET', 'POST'])
def logout():
    if request.method == 'POST':
        session.pop('role', None)
        session.pop('username', None)
        session.pop('user', None)
        session.pop('loggedin', False)
        session.pop('id', None)
        return redirect(url_for('auth.login'))
    else:
        session.pop('role', None)
        session.pop('username', None)
        session.pop('user', None)
        session.pop('loggedin', False)
        session.pop('id', None)
        return redirect(url_for('auth.login'))


@ auth.route("/admin", methods=['GET', 'POST'])
def admin():
    if session['role'] == "Admin":
        if request.method == 'POST':
            return redirect(url_for('auth.usermod'))
        else:
            return redirect(url_for('auth.usermod'))
    else:
        return redirect(url_for('views.home'))


@auth.route("/reg", methods=['GET', 'POST'])
def usermod():
    if session['role'] == 'Admin':
        print(session['role'])
        if request.method == 'POST':
            utype = request.form["utype"]
            email = request.form['email']
            username = request.form['username']
            password = request.form['password']
            hashed = (bcrypt.hashpw(password.encode('utf-8'), hasher))
            print(email, ", ", username, ", ", password, ", ", utype)
            loggd = userd(u_mail=email, u_role=utype, username=username,
                          paswd=hashed)
            db.session.add(loggd)
            db.session.commit()
            flash("success")
            db.session.close()
            connection = db.session.connection()
            res = pd.DataFrame(connection.execute(
                f"SELECT * FROM userd "))
            for i in res.values:
                rests = (i)
            return render_template("register.html", usr=rests)
        else:

            return render_template("register.html")
    else:
        return redirect(url_for('auth.login'))
