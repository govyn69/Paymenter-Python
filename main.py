"""Paymenter Python - FastAPI application entry point."""

from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.database import engine, Base
from app.core.init_db import init_database
from app.auth.router import router as auth_router
from app.admin.router import router as admin_router
from app.customer.router import router as customer_router
from app.api.router import router as api_router
from app.billing.router import router as billing_router

app = FastAPI(title=settings.APP_NAME, debug=settings.APP_DEBUG)

# Session middleware
app.add_middleware(SessionMiddleware, secret_key=settings.SESSION_SECRET_KEY)

# Static files
app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")
templates.env.globals["settings"] = settings

# Mount routers
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(customer_router)
app.include_router(api_router)
app.include_router(billing_router)

# Initialize database on startup
@app.on_event("startup")
def on_startup():
    init_database()


@app.get("/", response_class=HTMLResponse)
def root():
    return RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}


# 404 handler
@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    return templates.TemplateResponse("shared/404.html", {"request": request, "settings": settings}, status_code=404)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(__import__("os").environ.get("PORT", "8000")),
        reload=settings.APP_DEBUG,
    )
