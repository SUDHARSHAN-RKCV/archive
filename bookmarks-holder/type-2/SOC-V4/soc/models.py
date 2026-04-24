from email.policy import default
from enum import unique
from numpy import True_
from sqlalchemy import false, null
from . import db
from flask_login import current_user, logout_user, UserMixin, login_user, login_required, LoginManager


class srcip(db.Model, UserMixin):
    __table_args__ = {"schema": "SOC_Toolkit"}
    id = db.Column(db.Integer, primary_key=True)
    src_ip = db.Column(db.String(150))
    case_date = db.Column(db.Date)
    sf_case = db.Column(db.Integer)
    attack_type = db.Column(db.String(150))
    location = db.Column(db.String(150))
    abuse_date = db.Column(db.DateTime)
    confidence_score = db.Column(db.String(150))
    target = db.Column(db.String(150))
    hit_count = db.Column(db.Integer)


class userd(db.Model, UserMixin):
    __table_args__ = {"schema": "SOC_Toolkit"}
    id = db.Column(db.Integer, primary_key=True)
    u_mail = db.Column(db.String(256), unique=True)
    username = db.Column(db.String(256))
    u_role = db.Column(db.String(256))
    paswd = db.Column(db.String)


class ctracker(db.Model, UserMixin):
    __table_args__ = {"schema": "SOC_Toolkit"}
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(256))
    case_date = db.Column(db.Date)
    sf_case = db.Column(db.BIGINT)
