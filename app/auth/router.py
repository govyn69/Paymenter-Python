"""Authentication routes."""

from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_user
from app.auth.service import authenticate_user, create_access_token_for_user, create_user, get_user_by_email
from app.core.security import create_access_token, generate_token
from app.database import get_db
from app.models.user import User
from app.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

templates = Jinja2Templates(directory="templates")
templates.env.globals["settings"] = settings


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("auth/login.html", {"request": request, "settings": settings})


@router.post("/login")
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = authenticate_user(db, email, password)
    if not user:
        return templates.TemplateResponse(
            "auth/login.html",
            {"request": request, "settings": settings, "error": "Invalid email or password"},
            status_code=400,
        )
    token = create_access_token_for_user(user)
    if user.is_admin:
        redirect_url = "/admin/dashboard"
    else:
        redirect_url = "/client/dashboard"
    response = RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return response


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse("auth/register.html", {"request": request, "settings": settings})


@router.post("/register")
def register(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        user = create_user(db, name=name, email=email, password=password, is_admin=False)
    except ValueError as e:
        return templates.TemplateResponse(
            "auth/register.html",
            {"request": request, "settings": settings, "error": str(e)},
            status_code=400,
        )
    from app.models.customer import Customer

    db.add(Customer(user_id=user.id))
    db.commit()
    return RedirectResponse(url="/auth/login?registered=1", status_code=status.HTTP_302_FOUND)


@router.post("/logout")
def logout():
    response = RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key="access_token")
    return response


@router.get("/verify-email")
def verify_email(token: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email_verification_token == token).first()
    if not user:
        return HTMLResponse(content="Invalid or expired verification token", status_code=400)
    user.email_verified = True
    user.email_verification_token = None
    db.commit()
    return RedirectResponse(url="/auth/login?verified=1", status_code=status.HTTP_302_FOUND)


@router.get("/me")
def current_user(user: User = Depends(require_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "is_admin": user.is_admin}
