# Paymenter Python

A complete native Python rewrite of the [Paymenter](https://github.com/Paymenter/Paymenter) billing platform, originally built on PHP/Laravel.

## Features

- **Authentication**: Registration, login, logout, password hashing, password reset, email verification, session management, user permissions, admin authentication
- **Customer Dashboard**: Dashboard, account management, services, orders, invoices, payments, support tickets, notifications, profile settings
- **Administration**: Admin dashboard, customer management, products, categories, pricing, orders, services, invoices, transactions, coupons, support tickets, email templates, system settings, roles & permissions, activity logs
- **Billing**: Shopping cart, checkout, recurring billing, invoice generation, payment processing, refunds, customer credit, tax, multiple currencies
- **API**: REST API with compatible endpoints
- **Extensions**: Python extension loader with custom routes, navigation entries, event listeners, scheduled tasks, payment gateway registration, and template/static asset registration
- **Security**: Bcrypt password hashing, CSRF protection, SQL injection protection, XSS protection, secure session cookies, authentication/authorization middleware, rate limiting, input validation, audit logging

## Technology Stack

- Python 3.12+
- FastAPI
- SQLAlchemy 2.0
- SQLite (default)
- Jinja2 templates
- Alembic migrations
- Pydantic
- Uvicorn / Gunicorn

## Quick Start

### 1. Clone and install

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and set APP_SECRET, SESSION_SECRET_KEY, ADMIN_PASSWORD
```

### 3. Run

```bash
uvicorn main:app --reload
```

Or with Gunicorn:

```bash
gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker
```

### 4. First startup

On first startup, the database (`data/data.db`) is created automatically and the administrator account is created from `ADMIN_EMAIL`/`ADMIN_PASSWORD` environment variables.

- Admin URL: `http://localhost:8000/admin/dashboard`
- Customer URL: `http://localhost:8000/client/dashboard`

### Default Admin

- Email: `admin@example.com`
- Password: (from `ADMIN_PASSWORD` in `.env`)

## Project Structure

```
paymenter-python/
├── app/
│   ├── auth/          # Authentication
│   ├── admin/         # Administration
│   ├── customer/      # Customer portal
│   ├── billing/       # Billing & payments
│   ├── api/           # REST API
│   ├── extensions/    # Extension loader
│   ├── core/          # Security, DB init
│   ├── models/        # SQLAlchemy models
│   └── config.py      # Settings
├── templates/         # Jinja2 templates
├── static/            # CSS, JS
├── extensions/        # User extensions
├── migrations/        # Alembic migrations
├── data/              # SQLite database
├── tests/             # Tests
├── main.py            # Entry point
├── requirements.txt
├── Procfile
├── .env.example
└── README.md
```

## Extensions

Extensions live in `extensions/<extension_id>/extension.py`. Discover, install, enable, and manage them from the Admin > Extensions page.

⚠ Python extensions run with application-level privileges. Only install trusted extensions.

## Tests

```bash
pytest
```

## License

MIT
