"""Application startup: database initialization and default data seeding."""

from sqlalchemy.orm import Session

from app.database import SessionLocal, engine
from app.models.system import Setting
from app.models.user import Permission, Role, User
from app.core.security import get_password_hash
from app.config import settings


def ensure_default_data(db: Session) -> None:
    """Seed default roles, permissions, and settings if not present."""
    # Default permissions
    default_permissions = [
        ("View Dashboard", "dashboard.view", "Can view the dashboard"),
        ("Manage Customers", "customers.manage", "Can manage customers"),
        ("Manage Products", "products.manage", "Can manage products"),
        ("Manage Orders", "orders.manage", "Can manage orders"),
        ("Manage Invoices", "invoices.manage", "Can manage invoices"),
        ("Manage Services", "services.manage", "Can manage services"),
        ("Manage Transactions", "transactions.manage", "Can manage transactions"),
        ("Manage Coupons", "coupons.manage", "Can manage coupons"),
        ("Manage Support Tickets", "tickets.manage", "Can manage support tickets"),
        ("Manage Email Templates", "email_templates.manage", "Can manage email templates"),
        ("Manage Settings", "settings.manage", "Can manage system settings"),
        ("Manage Roles & Permissions", "roles.manage", "Can manage roles and permissions"),
        ("View Activity Logs", "activity_logs.view", "Can view activity logs"),
        ("Manage Extensions", "extensions.manage", "Can manage extensions"),
    ]

    for name, slug, desc in default_permissions:
        if not db.query(Permission).filter(Permission.slug == slug).first():
            db.add(Permission(name=name, slug=slug, description=desc))
    db.commit()

    # Default roles
    admin_role = db.query(Role).filter(Role.slug == "admin").first()
    if not admin_role:
        admin_role = Role(name="Administrator", slug="admin", is_admin=True, description="Full access")
        db.add(admin_role)
        db.commit()
        db.refresh(admin_role)

    customer_role = db.query(Role).filter(Role.slug == "customer").first()
    if not customer_role:
        customer_role = Role(name="Customer", slug="customer", description="Customer access")
        db.add(customer_role)
        db.commit()
        db.refresh(customer_role)

    # Assign all permissions to admin role
    all_perms = db.query(Permission).all()
    admin_role.permissions = all_perms
    db.commit()

    # Create admin user from env if not exists
    admin_user = db.query(User).filter(User.email == settings.ADMIN_EMAIL).first()
    if not admin_user:
        admin_user = User(
            name=settings.ADMIN_NAME,
            email=settings.ADMIN_EMAIL,
            password_hash=get_password_hash(settings.ADMIN_PASSWORD),
            is_admin=True,
            email_verified=True,
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)
        admin_user.roles.append(admin_role)
        db.commit()

    # Default settings
    default_settings = {
        "site_name": settings.APP_NAME,
        "currency": "USD",
        "tax_rate": "0.00",
        "invoice_prefix": "INV-",
        "maintenance_mode": "false",
    }
    for key, value in default_settings.items():
        if not db.query(Setting).filter(Setting.key == key).first():
            db.add(Setting(key=key, value=value, type="string"))
    db.commit()


def init_database() -> None:
    """Initialize the database: create tables and seed default data."""
    from app.database import Base
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_default_data(db)
    finally:
        db.close()
