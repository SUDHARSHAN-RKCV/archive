# reset_password.py  — run this once
from app import create_app
from app.models import db, User

app = create_app()

with app.app_context():
    user = User.query.filter_by(email="admin@housebox.com").first()
    user.set_password("Admin@123")
    db.session.commit()
    print("Done. Verify:", user.check_password("Admin@123"))