"""Authentication dependencies."""

from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.models.user import User
from app.core.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


def get_current_user(
    request: Request, db: Session = Depends(get_db), token: Optional[str] = Depends(oauth2_scheme)
) -> Optional[User]:
    """Get the current authenticated user from session cookie or Bearer token."""
    user = None
    token_value = token

    # Fall back to session cookie
    if not token_value:
        token_value = request.cookies.get("access_token")

    if not token_value:
        return None

    try:
        payload = decode_token(token_value)
        if payload is None:
            return None
        user_id: int = int(payload.get("sub"))
    except (JWTError, ValueError, TypeError):
        return None

    user = db.query(User).filter(User.id == user_id).first()
    return user


def require_user(user: User = Depends(get_current_user)) -> User:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User inactive")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    if not user.is_admin and not user.has_role("admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    return user
