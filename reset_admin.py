
from app.config import settings
from app.db import SessionLocal
from app.models import User
from app.security import hash_password

db = SessionLocal()

try:
    username = settings.bootstrap_admin_username
    password = settings.bootstrap_admin_password

    user = db.query(User).filter_by(username=username).first()

    if user:
        user.password_hash = hash_password(password)
        user.is_active = True
        print(f"Updated administrator: {username}")
    else:
        user = User(
            username=username,
            password_hash=hash_password(password),
            role="admin",
            is_active=True
        )
        db.add(user)
        print(f"Created administrator: {username}")

    db.commit()
    print("Administrator credentials updated successfully.")

finally:
    db.close()
