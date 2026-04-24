from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import UUID
from flask import Flask
import uuid
from datetime import datetime
#from app import db
db = SQLAlchemy()
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    user_id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    email = db.Column(db.String(255), nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(6), nullable=True)
    user_created_on = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_modified_on = db.Column(db.DateTime, onupdate=datetime.utcnow)

    def get_id(self):
        return str(self.user_id)
    
