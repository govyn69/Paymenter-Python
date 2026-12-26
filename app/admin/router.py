"""Admin routes - full administration panel."""

from decimal import Decimal
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import require_admin
from app.database import get_db
from app.models.system import Setting, ActivityLog
from app.models.user import User, Role, Permission
from app.models.customer import Customer
from app.models.billing import (
    ProductCategory, Product, ProductPricing, Order, OrderItem,
    Service, Invoice, InvoiceItem, Transaction, Coupon
)
from app.models.support import Ticket, TicketReply
from app.config import settings

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

templates = Jinja2Templates(directory="templates")
templates.env.globals["settings"] = settings


def _log(db, user, action, details=None, ip=None):
    db.add(ActivityLog(user_id=user.id, action=action, details=details, ip_address=ip))
    db.commit()


# ---------- Dashboard ----------
@router.get("/dashboard", response_class=HTMLResponse)
def admin_dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    total_customers = db.query(Customer).count()
    total_products = db.query(Product).count()
    total_orders = db.query(Order).count()
    total_invoices = db.query(Invoice).count()
    total_revenue = db.query(Invoice).filter(Invoice.status == "paid").with_entities(Invoice.total).all()
    revenue = sum(float(r[0] or 0) for r in total_revenue)
    pending_invoices = db.query(Invoice).filter(Invoice.status == "unpaid").count()
    recent_orders = db.query(Order).options(joinedload(Order.customer)).order_by(Order.created_at.desc()).limit(5).all()
    recent_tickets = db.query(Ticket).options(joinedload(Ticket.customer)).order_by(Ticket.created_at.desc()).limit(5).all()

    return templates.TemplateResponse("admin/dashboard.html", {
        "request": request, "user": user,
        "total_customers": total_customers, "total_products": total_products,
        "total_orders": total_orders, "total_invoices": total_invoices,
        "revenue": revenue, "pending_invoices": pending_invoices,
        "recent_orders": recent_orders, "recent_tickets": recent_tickets,
    })


# ---------- Customers ----------
@router.get("/customers", response_class=HTMLResponse)
def admin_customers(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    customers = db.query(Customer).options(joinedload(Customer.user)).order_by(Customer.created_at.desc()).all()
    return templates.TemplateResponse("admin/customers.html", {"request": request, "user": user, "customers": customers})


@router.get("/customers/create", response_class=HTMLResponse)
def admin_customer_create_page(request: Request, user: User = Depends(require_admin)):
    return templates.TemplateResponse("admin/customer_form.html", {"request": request, "user": user, "customer": None})


@router.post("/customers/create")
def admin_customer_create(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    company_name: str = Form(""),
    phone: str = Form(""),
    address_line1: str = Form(""),
    city: str = Form(""),
    state: str = Form(""),
    postal_code: str = Form(""),
    country: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    from app.auth.service import create_user, get_user_by_email
    from app.core.security import generate_token
    try:
        u = create_user(db, name=name, email=email, password="TempPass123!", is_admin=False)
        u.email_verified = True
        u.email_verification_token = None
        db.commit()
        db.refresh(u)
        c = Customer(user_id=u.id, company_name=company_name or None, phone=phone or None,
                     address_line1=address_line1 or None, city=city or None, state=state or None,
                     postal_code=postal_code or None, country=country or None)
        db.add(c)
        db.commit()
        _log(db, user, "customer_created", f"Created customer {email}")
        return RedirectResponse(url="/admin/customers", status_code=status.HTTP_302_FOUND)
    except ValueError as e:
        return templates.TemplateResponse("admin/customer_form.html", {
            "request": request, "user": user, "customer": None, "error": str(e)
        }, status_code=400)


@router.get("/customers/{customer_id}", response_class=HTMLResponse)
def admin_customer_detail(customer_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    customer = db.query(Customer).options(joinedload(Customer.user), joinedload(Customer.invoices), joinedload(Customer.services), joinedload(Customer.tickets)).filter(Customer.id == customer_id).first()
    if not customer:
        return HTMLResponse("Customer not found", status_code=404)
    return templates.TemplateResponse("admin/customer_detail.html", {"request": request, "user": user, "customer": customer})


@router.post("/customers/{customer_id}/delete")
def admin_customer_delete(customer_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if customer:
        db.delete(customer)
        db.commit()
        _log(db, user, "customer_deleted", f"Deleted customer id {customer_id}")
    return RedirectResponse(url="/admin/customers", status_code=status.HTTP_302_FOUND)


# ---------- Products ----------
@router.get("/products", response_class=HTMLResponse)
def admin_products(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    products = db.query(Product).options(joinedload(Product.category)).order_by(Product.created_at.desc()).all()
    categories = db.query(ProductCategory).all()
    return templates.TemplateResponse("admin/products.html", {"request": request, "user": user, "products": products, "categories": categories})


@router.get("/products/create", response_class=HTMLResponse)
def admin_product_create_page(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    categories = db.query(ProductCategory).all()
    return templates.TemplateResponse("admin/product_form.html", {"request": request, "user": user, "product": None, "categories": categories})


@router.post("/products/create")
def admin_product_create(
    name: str = Form(...),
    slug: str = Form(...),
    description: str = Form(""),
    category_id: str = Form(""),
    is_recurring: str = Form("off"),
    is_active: str = Form("on"),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    cat_id = int(category_id) if category_id else None
    p = Product(name=name, slug=slug, description=description or None, category_id=cat_id,
                is_recurring=(is_recurring == "on"), is_active=(is_active == "on"))
    db.add(p)
    db.commit()
    db.refresh(p)
    _log(db, user, "product_created", f"Created product {name}")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_302_FOUND)


@router.post("/products/{product_id}/delete")
def admin_product_delete(product_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    p = db.query(Product).filter(Product.id == product_id).first()
    if p:
        db.delete(p)
        db.commit()
        _log(db, user, "product_deleted", f"Deleted product id {product_id}")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_302_FOUND)


# ---------- Product Pricing ----------
@router.post("/products/{product_id}/pricing")
def admin_product_pricing(
    product_id: int,
    name: str = Form(...),
    price: str = Form(...),
    currency: str = Form("USD"),
    billing_cycle: str = Form("monthly"),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    pp = ProductPricing(product_id=product_id, name=name, price=Decimal(price), currency=currency, billing_cycle=billing_cycle)
    db.add(pp)
    db.commit()
    _log(db, user, "product_pricing_created", f"Added pricing {name} to product {product_id}")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_302_FOUND)


# ---------- Categories ----------
@router.get("/categories", response_class=HTMLResponse)
def admin_categories(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    categories = db.query(ProductCategory).all()
    return templates.TemplateResponse("admin/categories.html", {"request": request, "user": user, "categories": categories})


@router.post("/categories/create")
def admin_category_create(name: str = Form(...), slug: str = Form(...), description: str = Form(""), db: Session = Depends(get_db), user: User = Depends(require_admin)):
    c = ProductCategory(name=name, slug=slug, description=description or None)
    db.add(c)
    db.commit()
    _log(db, user, "category_created", f"Created category {name}")
    return RedirectResponse(url="/admin/categories", status_code=status.HTTP_302_FOUND)


# ---------- Orders ----------
@router.get("/orders", response_class=HTMLResponse)
def admin_orders(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    orders = db.query(Order).options(joinedload(Order.customer)).order_by(Order.created_at.desc()).all()
    return templates.TemplateResponse("admin/orders.html", {"request": request, "user": user, "orders": orders})


@router.post("/orders/{order_id}/delete")
def admin_order_delete(order_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    o = db.query(Order).filter(Order.id == order_id).first()
    if o:
        db.delete(o)
        db.commit()
        _log(db, user, "order_deleted", f"Deleted order id {order_id}")
    return RedirectResponse(url="/admin/orders", status_code=status.HTTP_302_FOUND)


# ---------- Invoices ----------
@router.get("/invoices", response_class=HTMLResponse)
def admin_invoices(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    invoices = db.query(Invoice).options(joinedload(Invoice.customer)).order_by(Invoice.created_at.desc()).all()
    return templates.TemplateResponse("admin/invoices.html", {"request": request, "user": user, "invoices": invoices})


@router.post("/invoices/{invoice_id}/delete")
def admin_invoice_delete(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if inv:
        db.delete(inv)
        db.commit()
        _log(db, user, "invoice_deleted", f"Deleted invoice id {invoice_id}")
    return RedirectResponse(url="/admin/invoices", status_code=status.HTTP_302_FOUND)


# ---------- Services ----------
@router.get("/services", response_class=HTMLResponse)
def admin_services(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    services = db.query(Service).options(joinedload(Service.customer), joinedload(Service.product)).order_by(Service.created_at.desc()).all()
    return templates.TemplateResponse("admin/services.html", {"request": request, "user": user, "services": services})


@router.post("/services/{service_id}/delete")
def admin_service_delete(service_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    s = db.query(Service).filter(Service.id == service_id).first()
    if s:
        db.delete(s)
        db.commit()
        _log(db, user, "service_deleted", f"Deleted service id {service_id}")
    return RedirectResponse(url="/admin/services", status_code=status.HTTP_302_FOUND)


# ---------- Transactions ----------
@router.get("/transactions", response_class=HTMLResponse)
def admin_transactions(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    transactions = db.query(Transaction).options(joinedload(Transaction.customer)).order_by(Transaction.created_at.desc()).all()
    return templates.TemplateResponse("admin/transactions.html", {"request": request, "user": user, "transactions": transactions})


# ---------- Coupons ----------
@router.get("/coupons", response_class=HTMLResponse)
def admin_coupons(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    coupons = db.query(Coupon).order_by(Coupon.created_at.desc()).all()
    return templates.TemplateResponse("admin/coupons.html", {"request": request, "user": user, "coupons": coupons})


@router.post("/coupons/create")
def admin_coupon_create(
    code: str = Form(...),
    discount_type: str = Form("percent"),
    discount_value: str = Form(...),
    max_uses: str = Form(""),
    expires_at: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    cp = Coupon(code=code, discount_type=discount_type, discount_value=Decimal(discount_value),
                max_uses=int(max_uses) if max_uses else None,
                expires_at=datetime.fromisoformat(expires_at) if expires_at else None)
    db.add(cp)
    db.commit()
    _log(db, user, "coupon_created", f"Created coupon {code}")
    return RedirectResponse(url="/admin/coupons", status_code=status.HTTP_302_FOUND)


@router.post("/coupons/{coupon_id}/delete")
def admin_coupon_delete(coupon_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    c = db.query(Coupon).filter(Coupon.id == coupon_id).first()
    if c:
        db.delete(c)
        db.commit()
        _log(db, user, "coupon_deleted", f"Deleted coupon id {coupon_id}")
    return RedirectResponse(url="/admin/coupons", status_code=status.HTTP_302_FOUND)


# ---------- Support Tickets ----------
@router.get("/tickets", response_class=HTMLResponse)
def admin_tickets(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    tickets = db.query(Ticket).options(joinedload(Ticket.customer)).order_by(Ticket.created_at.desc()).all()
    return templates.TemplateResponse("admin/tickets.html", {"request": request, "user": user, "tickets": tickets})


@router.post("/tickets/{ticket_id}/reply")
def admin_ticket_reply(
    ticket_id: int,
    message: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        return HTMLResponse("Ticket not found", status_code=404)
    reply = TicketReply(ticket_id=ticket_id, user_id=user.id, message=message)
    db.add(reply)
    ticket.status = "pending"
    db.commit()
    _log(db, user, "ticket_replied", f"Replied to ticket {ticket.ticket_number}")
    return RedirectResponse(url=f"/admin/tickets/{ticket_id}", status_code=status.HTTP_302_FOUND)


@router.get("/tickets/{ticket_id}", response_class=HTMLResponse)
def admin_ticket_detail(ticket_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    ticket = db.query(Ticket).options(joinedload(Ticket.customer), joinedload(Ticket.replies)).filter(Ticket.id == ticket_id).first()
    if not ticket:
        return HTMLResponse("Ticket not found", status_code=404)
    return templates.TemplateResponse("admin/ticket_detail.html", {"request": request, "user": user, "ticket": ticket})


# ---------- Settings ----------
@router.get("/settings", response_class=HTMLResponse)
def admin_settings(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    settings_rows = db.query(Setting).all()
    settings_dict = {s.key: s.value for s in settings_rows}
    return templates.TemplateResponse("admin/settings.html", {"request": request, "user": user, "settings": settings_dict})


@router.post("/settings")
def admin_settings_save(
    site_name: str = Form(""),
    currency: str = Form("USD"),
    tax_rate: str = Form("0.00"),
    invoice_prefix: str = Form("INV-"),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    for key, value in [("site_name", site_name), ("currency", currency), ("tax_rate", tax_rate), ("invoice_prefix", invoice_prefix)]:
        s = db.query(Setting).filter(Setting.key == key).first()
        if s:
            s.value = value
        else:
            db.add(Setting(key=key, value=value, type="string"))
    db.commit()
    _log(db, user, "settings_updated", "Updated system settings")
    return RedirectResponse(url="/admin/settings", status_code=status.HTTP_302_FOUND)


# ---------- Roles & Permissions ----------
@router.get("/roles", response_class=HTMLResponse)
def admin_roles(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    roles = db.query(Role).options(joinedload(Role.permissions)).all()
    permissions = db.query(Permission).all()
    users = db.query(User).all()
    return templates.TemplateResponse("admin/roles.html", {"request": request, "user": user, "roles": roles, "permissions": permissions, "users": users})


@router.post("/roles/create")
def admin_role_create(name: str = Form(...), slug: str = Form(...), description: str = Form(""), is_admin: str = Form("off"), db: Session = Depends(get_db), user: User = Depends(require_admin)):
    r = Role(name=name, slug=slug, description=description or None, is_admin=(is_admin == "on"))
    db.add(r)
    db.commit()
    _log(db, user, "role_created", f"Created role {name}")
    return RedirectResponse(url="/admin/roles", status_code=status.HTTP_302_FOUND)


# ---------- Activity Logs ----------
@router.get("/activity-logs", response_class=HTMLResponse)
def admin_activity_logs(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    logs = db.query(ActivityLog).options(joinedload(ActivityLog.user)).order_by(ActivityLog.created_at.desc()).limit(100).all()
    return templates.TemplateResponse("admin/activity_logs.html", {"request": request, "user": user, "logs": logs})


# ---------- Extensions ----------
@router.get("/extensions", response_class=HTMLResponse)
def admin_extensions(request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    from app.extensions.loader import ExtensionLoader
    loader = ExtensionLoader()
    discovered = loader.discover()
    installed = loader.list_installed(db)
    installed_map = {e["id"]: e for e in installed}
    for d in discovered:
        d.update(installed_map.get(d["id"], {"is_installed": False, "is_enabled": False}))
    return templates.TemplateResponse("admin/extensions.html", {"request": request, "user": user, "extensions": discovered})


@router.post("/extensions/{extension_id}/install")
def admin_extension_install(extension_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    from app.extensions.loader import ExtensionLoader
    loader = ExtensionLoader()
    ok = loader.install_extension(extension_id, db)
    if not ok:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Failed to install extension")
    _log(db, user, "extension_installed", f"Installed extension {extension_id}")
    return RedirectResponse(url="/admin/extensions", status_code=status.HTTP_302_FOUND)


@router.post("/extensions/{extension_id}/uninstall")
def admin_extension_uninstall(extension_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    from app.extensions.loader import ExtensionLoader
    loader = ExtensionLoader()
    loader.uninstall_extension(extension_id, db)
    _log(db, user, "extension_uninstalled", f"Uninstalled extension {extension_id}")
    return RedirectResponse(url="/admin/extensions", status_code=status.HTTP_302_FOUND)


@router.post("/extensions/{extension_id}/enable")
def admin_extension_enable(extension_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    from app.extensions.loader import ExtensionLoader
    loader = ExtensionLoader()
    loader.enable_extension(extension_id, db)
    _log(db, user, "extension_enabled", f"Enabled extension {extension_id}")
    return RedirectResponse(url="/admin/extensions", status_code=status.HTTP_302_FOUND)


@router.post("/extensions/{extension_id}/disable")
def admin_extension_disable(extension_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    from app.extensions.loader import ExtensionLoader
    loader = ExtensionLoader()
    loader.disable_extension(extension_id, db)
    _log(db, user, "extension_disabled", f"Disabled extension {extension_id}")
    return RedirectResponse(url="/admin/extensions", status_code=status.HTTP_302_FOUND)
