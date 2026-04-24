from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from os import path
from flask_login import LoginManager
db = SQLAlchemy()


def create_app():
    app = Flask(__name__)
    app.secret_key = 'apq9whqp9a8aergh16e5h1s6e5hzse65h1ahe0y8rq'
    app.config['secret_key'] = 'apq9whqp9a8aergh16e5h1s6e5hzse65h1ahe0y8rq'

    app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:passq123@localhost:5432/ipvalidtor'
    db = SQLAlchemy(app)

    from .views import views
    from .auth import auth
    # app.register_blueprint(auth_blueprint)

    app.register_blueprint(views, url_prefix='/')
    app.register_blueprint(auth, url_prefix='/')

    create_database(app)

    return app


def create_database(app):
    from .models import srcip
    if not path.exists('postgresql: // localhost/srcip'):
        db.create_all(app=app)
        print('Created Database!')
