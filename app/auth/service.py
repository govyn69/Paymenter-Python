"""Authentication service layer."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.security import create_access_token, generate_token, get_password_hash, verify_password
from app.models.user import User


def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    user = db.query(User).filter(User.email == email).first()
    if not user:
        return None
    if not verify_password(password, user.password_hash):
        return None
    if not user.is_active:
        return None
    return user


def create_user(
    db: Session,
    name: str,
    email: str,
    password: str,
    is_admin: bool = False,
) -> User:
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise ValueError("Email already registered")
    user = User(
        name=name,
        email=email,
        password_hash=get_password_hash(password),
        is_admin=is_admin,
        email_verification_token=generate_token(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    return db.query(User).filter(User.email == email).first()


def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    return db.query(User).filter(User.id == user_id).first()


def create_access_token_for_user(user: User) -> str:
    return create_access_token(data={"sub": str(user.id)})
