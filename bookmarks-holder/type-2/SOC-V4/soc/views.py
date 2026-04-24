#from curses import meta
import datetime
import hashlib
import inspect
from time import sleep
from tokenize import StringPrefix
from sqlalchemy import false, null
import werkzeug.exceptions
from werkzeug.exceptions import HTTPException
from datetime import date
import secrets
from passlib.hash import sha256_crypt
from webbrowser import get
from flask import Flask, Blueprint, Request, redirect, render_template, request, url_for, flash, logging, g, session
from numpy import append
from soc.models import srcip, userd, ctracker
from soc import db
import soc
from flask import g as glo
from soc import views
import bcrypt
import base64
import json
import requests
from soc.countries import countriesli
import pandas as pd
from netaddr import *
from soc import datemaker
from flask_login import current_user, logout_user, UserMixin, login_user, login_required, LoginManager
login_manager = LoginManager()
login_manager.login_view = 'views.login'
views = Blueprint('views', __name__)
soc.secret_key = 'apq9whqp9a8he0y8rq'
hasher = bcrypt.gensalt()


@ views.errorhandler(werkzeug.exceptions.BadRequest)
def handle_bad_request():
    return render_template('404.html'), 400


@ views.errorhandler(werkzeug.exceptions.BadRequest)
def handle_bad_request(e):
    return render_template('404.html'), 404


# routes for  authenticatoin and authorization
USR_TABLE = '"SOC_Toolkit".userd'
SRC_TABLE = '"SOC_Toolkit".srcip'
TRK_TABLE = '"SOC_Toolkit".tracker'


@views.route("/login", methods=['GET', 'POST'])
def login():
    msg = ''
    if request.method == 'POST':
        try:
            username = request.form['username']   # username in form
            userpas = (request.form['password'])  # password in form
            urole = ''                            # user role placeholder from db
            dbhash = ''                           # password hash db placeholder
            userpass = str(userpas)
            cursor = db.session.connection()
            # get hash from db -> dbhash
            pwssd = (cursor.execute(
                f"SELECT paswd FROM {USR_TABLE} WHERE username = '{username}'"))
            for i in pwssd:
                dbhash = str(i)
            dbhashed = dbhash.replace("(", "").replace(
                ")", "").replace(",", "").replace("'", "")
            if dbhashed == '':
                msg = "Incorrect username/password!"  # check for user existance in db
                return render_template("login.html", msg=msg)
            else:
                if sha256_crypt.verify(userpass, dbhashed):
                    # get user role from db -> usertype
                    rtype = (cursor.execute(
                        f"SELECT u_role FROM {USR_TABLE} WHERE username = '{username}'"))
                    for u in rtype:
                        urole1 = u
                    urole = urole1
                    usertypes = str(urole)
                    usertype = usertypes.replace("'", "").replace(
                        ',', '').replace("(", "").replace(')', '')
                    session['username'] = username
                    session['role'] = usertype
                    db.session.close()
                    return redirect(url_for('views.sftracker', urole=session['role']))
                else:
                    msg = "Incorrect Password!"  # check for user existance in db
                    return render_template("login.html", msg=msg)
        finally:
            db.session.close()
    else:
        session.clear()
        session['username'] = ''
        return render_template("login.html", msg=msg)


@ views.route("/logout", methods=['GET', 'POST'])
def logout():
    if request.method == 'POST':
        session.clear()
        session.pop('role', None)

        # 'role' in session = ''
        sleep(0.5)
        return redirect(url_for('views.login'))
    else:
        session.clear()
        session.pop('role', None)

        # 'role' in session = ''
        sleep(0.5)
        return render_template('login.html')

# routes for page render


@ views.route('/', methods=['GET'])
@ views.route("/home", methods=['GET'])
@ views.route("/salesforceid", methods=['GET', 'POST'])
def sftracker():
    if "role" in session and session['role'] != '':
        if request.method == 'POST':
            try:
                sftracker.ip = request.form["sf_id"]
                sf = sfcheck(sftracker.ip)
                hit_count = hitcount(ip=sftracker.ip)
                sfl = sf2(ip=sftracker.ip)
                if len(sfl) > 5:
                    sfl1 = (sfl[10:])
                    sfli = sfl1.replace("   ", ", ")
                else:
                    sfli = sfl
            except:
                pass
            finally:
                db.session.close()
            return render_template("sf.html", sf=sf, ip=sftracker.ip, sf2=sfli,  hit_count=hit_count)
        else:
            return render_template("sftrack.html")

    else:
        return redirect(url_for('views.login'))


@ views.route("/admin", methods=['GET', 'POST'])
def admin():
    if 'role' in session and session['role'] == "Admin":
        if request.method == 'POST':
            return redirect(url_for('views.usermod'))
        else:
            return redirect(url_for('views.usermod'))
    else:
        return redirect(url_for('views.sftracker'))


@views.route("/addr", methods=['GET', 'POST'])
def usernew():
    if request.method == 'POST':
        try:
            utype = request.form["utype"]
            email = request.form['email']
            username = request.form['username']
            password = request.form['password']
            newpas = password
            # hashed = (bcrypt.hashpw(newpas.encode('UTF-8'), hasher))
            hashed = sha256_crypt.encrypt(newpas)
            loggd = userd(u_mail=email, u_role=utype, username=username,
                          paswd=hashed)
            db.session.add(loggd)
            db.session.commit()
        except:
            pass
        finally:
            db.session.close()
        return render_template("register.html")
    else:
        return render_template("register.html")


@views.route("/reg", methods=['GET', 'POST'])
def usermod():
    if 'role' in session and session['role'] == 'Admin':
        if request.method == 'POST':
            try:
                utype = request.form["utype"]
                email = request.form['email']
                username = request.form['username']
                password = request.form['password']
                newpas = password
                # hashed = (bcrypt.hashpw(newpas.encode('UTF-8'), hasher))
                hashed = sha256_crypt.encrypt(newpas)
                loggd = userd(u_mail=email, u_role=utype, username=username,
                              paswd=hashed)
                db.session.add(loggd)
                db.session.commit()
                flash("success")
            finally:
                db.session.close()
            return render_template("register.html")
        else:
            return render_template("register.html")
    else:
        return redirect(url_for('views.logout'))


@views.route("/passch", methods=['GET', 'POST'])
def passmod():
    if request.method == 'POST':
        try:
            utype = request.form["utype"]
            email = request.form['email']
            username = request.form['username']
            password = request.form['password']
            newpas = password
            # hashed = (bcrypt.hashpw(newpas.encode('UTF-8'), hasher))
            hashed = sha256_crypt.encrypt(newpas)
            connection = db.session.connection()
            connection.execute(
                f"UPDATE {USR_TABLE} SET paswd='{hashed}'WHERE u_mail='{email}';")
            db.session.commit()
        except:
            pass
        finally:
            db.session.close()
        return render_template("register.html")
    else:
        return redirect(url_for('views.logout'))


def home():
    if 'role' in session != '':
        sleep(1)
        return render_template("sftrack.html")
    return redirect(url_for('views.logout'))

# validation mechanism to take user input check against online and offline db  with logging


@ views.route('/validator', methods=['GET', 'POST'])
def validator():
    if session['role'] != 'Lead':
        if request.method == 'POST':
            ip_add = request.form["src_ip"]
            case_date = request.form["case_date"]
            sf_case = request.form["sf_id"]
            atack_type = request.form["attc"]
            hit_countin = request.form["hits"]
            app_env = request.form["app_env"]
            if IPAddress(ip_add).is_private():
                iptype = 'Private / Internal'
                return render_template("non-querry.html", urole=session['role'], ip_add=ip_add, type=iptype)
            elif IPAddress(ip_add).is_loopback():
                iptype = 'Loopback / Internal'
                return render_template("non-querry.html", urole=session['role'], ip_add=ip_add, type=iptype)
            else:
                validator.ip = ip_add
                abuseapi(ip=ip_add)
                iploc(ip=ip_add)
                hit_ct = hitcount(ip=ip_add)
                hit_total = hit_ct + int(hit_countin)
                in_db = ipcount(validator.ip)
                abuse_date = abuseapi.abuse_date
                reports = abuseapi.repcount
                isp = abuseapi.isp
                location = iploc.s
                confidence_score = abuseapi.confidence
                unm = session['username']
                cdt = datetime.date.today()
                ventry(src_ip=ip_add, case_date=case_date, sf_case=sf_case, attack_type=atack_type, location=location,
                       abuse_date=abuse_date, confidence_score=confidence_score, target=app_env, hit_count=hit_countin, username=unm)

                db.session.close()

            return render_template("querry.html", urole=session['role'], ip_add=ip_add, isp=isp, hit_count=hit_total, location=location, confidence_score=confidence_score, reports=reports, abuse_date=abuse_date, in_db=in_db)
        else:
            return render_template("validator.html", urole=session['role'])
    else:
        return render_template("sftrack.html", urole=session['role'])


def ventry(src_ip, case_date, sf_case, attack_type, location, abuse_date, confidence_score, target, hit_count, username):
    connection = db.session.connection()
    res = pd.DataFrame(connection.execute(
        f"select SF_CASE from {SRC_TABLE} where sf_case = '{sf_case}'"))
    if res.empty:
        loggd = srcip(src_ip=src_ip, case_date=case_date, sf_case=sf_case, attack_type=attack_type, location=location,
                      abuse_date=abuse_date, confidence_score=confidence_score, target=target, hit_count=hit_count)
        trak = ctracker(username=username,
                        case_date=case_date, sf_case=sf_case)
        db.session.add(loggd)
        db.session.commit()
        db.session.add(trak)
        db.session.commit()
        db.session.close()
    else:
        pass


@ views.route("/querry", methods=['GET', 'POST'])
def result():
    if request.method == 'POST':
        if 'role' in session and session['role'] == 'Admin' or 'Lead':
            return render_template("querry.html")
        else:
            return redirect(url_for('views.logout'))
    else:
        return redirect(url_for('views.sftracker'))
# round robin


@ views.route("/robin", methods=['GET', 'POST'])
def tracker():
    try:
        date = datetime.datetime.now()
        datemaker.datemkr()
        connection = db.session.connection()
        ROW = connection.execute(f'select * from "SOC_Toolkit".userd')
        sre = connection.execute(
            f'select username from "SOC_Toolkit".userd')
        ROWS = ROW.fetchall()
        sre2 = str(sre.fetchall())
        ulist = pd.DataFrame(ROWS)
        # print(ulist.username)
        sre1 = sre2.replace("('", "").replace(
            "'),('", ",").replace("',)", "")
        socsre = ulist.username
        today = date.today()
        cdte = today.strftime('%Y-%m-%d')
        crdte = datemaker.datemkr.tdate
        cdate = "'"+cdte+"'"
        wsdate = "'2022-06-26'"
        msidate = str(datemaker.datemkr.month_start)
        msdate = "'"+msidate+"'"
        # print(msdate)
        # fetch current month case value
        for i in socsre:
            l = "'"+i+"'"
            csdate = connection.execute(
                f'select count(*) FROM "SOC_Toolkit".ctracker WHERE case_date >= {msdate}  and username ={l}')
            rows = (csdate.fetchall())
            mlist = (pd.DataFrame(rows))
            # print(mlist.count)
            csedate = mlist.count
        # fetch current date case value
        for i in socsre:
            l = "'"+i+"'"
            csdate = connection.execute(
                f'SELECT count(*) FROM "SOC_Toolkit".ctracker WHERE case_date={cdate} and username ={l}')
            rows = (csdate.fetchall())
            clist = (pd.DataFrame(rows))
            # #print("today", l, clist)
            csedate = clist.count
            #print("today", csedate)
        # generate rport for current month

        # generate rport for current date
            c_rpt = connection.execute(
                f'SELECT count(*) FROM "SOC_Toolkit".ctracker WHERE case_date={cdate}')

            fname = f'SOC_case{cdate}.xls'

            rows = (csdate.fetchall())
        # combine username , month  , weekly , today and parse to ui

        # sample data for testing
        cadt = 6
    finally:
        db.session.close()
    return render_template("tracker.html", SRES=socsre, user=sre, date=crdte, mday='cmonth',  tday='cdays')

# for editing valdated ip details


@ views.route("/log-edit", methods=['GET', 'POST'])
def loggedit():
    if 'role' in session and session['role'] != 'Lead':
        ip_add = request.form["src_ip"]
        case_date = request.form["case_date"]
        sf_case = request.form["sf_id"]
        atack_type = request.form["attc"]
        hit_countin = request.form["hits"]
        app_env = request.form["app_env"]
        connection = db.session.connection()
        ROW = pd.DataFrame(connection.execute(
            "select * from {SRC_TABLE} where  sf_case = '{sf_case}' "))
        db.session.close()
    else:
        return redirect(url_for('views.login'))
    pass


def abuseapi(ip):
    src = ip,
    # Defining the api-endpoint
    url = 'https://api.abuseipdb.com/api/v2/check'
    querystring = {
        'ipAddress': src,
        'maxAgeInDays': '365'
    }
    headers = {
        'Accept': 'application/json',
        'Key': '12e00173b04c5c9ce5f09ab212b864204e0d8e474a56101a10382c60429cb3533ace18bb1b577baa'
    }
    response = requests.request(method='GET', url=url,
                                headers=headers, params=querystring)
    abuseapi.respo = response
    abuseapi.confidence = str(
        response.json()["data"]["abuseConfidenceScore"]) + "%"
    abuseapi.country = str(response.json()["data"]["countryCode"])
    abuseapi.isp = str(response.json()["data"]["isp"])
    abuseapi.repcount = str(response.json()["data"]["totalReports"])
    ab_date = str(response.json()["data"]["lastReportedAt"])
    if ab_date == "None":
        abuseapi.abuse_date = None
    else:
        abuseapi.abuse_date = ab_date
    return(abuseapi.confidence, abuseapi.country, abuseapi.isp, abuseapi.repcount, abuseapi.abuse_date, abuseapi.respo)


def iploc(ip):
    src = ip.replace("'", "")
    ur = f"http://ip-api.com/json/{src}"
    url = ur
    response = requests.get(url).json()
    a1 = response['city']
    b1 = response['regionName']
    c1 = response['country']
    loc = str(a1 + ", " + b1 + ", " + c1)
    iploc.s = loc.replace("'", "")
    return (iploc.s)


def ipcount(ipa):
    ip_add = ipa
    connection = db.session.connection()
    res = pd.DataFrame(connection.execute(
        f"SELECT COUNT(src_ip) FROM {SRC_TABLE} where src_ip ='{ip_add}'"))
    for i in res.values:
        rests = int(i)
        db.session.close()
    return rests

# check if sf case is already logged


def sfcheck(sf):
    connection = db.session.connection()
    res = pd.DataFrame(connection.execute(
        f"select SF_CASE from {SRC_TABLE} where src_ip = '{sf}'"))
    if res.empty:
        restz = "No Case Found"
        db.session.close()
    else:
        for i in res.values:
            count = i
            restz = int(count)
            db.session.close()
    return restz

# return all sf's for ip


def sf2(ip):
    connection = db.session.connection()
    res = pd.DataFrame(connection.execute(
        f"select SF_CASE from {SRC_TABLE} where src_ip='{ip}'"))

    if res.empty:
        sfs = "NONE"
        db.session.close()
    else:
        result = res.to_string(index=False)
        sfs = (result)
        db.session.close()
    return sfs

# return total hitcount for ip


def hitcount(ip):
    connection = db.session.connection()
    res = pd.DataFrame(connection.execute(
        f"SELECT SUM(hit_count) FROM {SRC_TABLE} WHERE src_ip='{ip}'"))
    for i in res.values:
        count = (i)
    if count == None:
        hitc = 0
        db.session.close()
    else:
        hitc = int(count)
        db.session.close()
    return hitc


class ipm_eta:

    pass


class int_meta:
    # return total hitcount for ip
    def hitcount(ip):
        connection = db.session.connection()
        res = pd.DataFrame(connection.execute(
            f"SELECT SUM(hit_count) FROM {SRC_TABLE} WHERE src_ip='{ip}'"))
        for i in res.values:
            count = (i)
        if count == None:
            hitc = 0
            db.session.close()
        else:
            hitc = int(count)
            db.session.close()
        return hitc
    # return all sf's for ip

    def sf2(ip):
        connection = db.session.connection()
        res = pd.DataFrame(connection.execute(
            f"select SF_CASE from {SRC_TABLE} where src_ip='{ip}'"))

        if res.empty:
            sfs = "NONE"
            db.session.close()
        else:
            result = res.to_string(index=False)
            sfs = (result)
            db.session.close()
        return sfs
    # check if sf case is already logged

    def sfcheck(sf):
        connection = db.session.connection()
        res = pd.DataFrame(connection.execute(
            f"select SF_CASE from {SRC_TABLE} where src_ip = '{sf}'"))
        if res.empty:
            restz = "No Case Found"
            db.session.close()
        else:
            for i in res.values:
                count = i
                restz = int(count)
                db.session.close()
        return restz
    pass
