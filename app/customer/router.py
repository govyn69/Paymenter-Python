"""Customer routes - customer dashboard and portal."""

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import require_user
from app.database import get_db
from app.models.user import User
from app.models.customer import Customer
from app.models.billing import Order, Invoice, Service, Transaction, Coupon, Product, ProductPricing, OrderItem, InvoiceItem
from app.models.support import Ticket, TicketReply
from app.config import settings

router = APIRouter(prefix="/client", tags=["client"], dependencies=[Depends(require_user)])

templates = Jinja2Templates(directory="templates")
templates.env.globals["settings"] = settings


def _get_customer(db, user):
    return db.query(Customer).filter(Customer.user_id == user.id).first()


# ---------- Dashboard ----------
@router.get("/dashboard", response_class=HTMLResponse)
def client_dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    invoices = db.query(Invoice).filter(Invoice.customer_id == customer.id).order_by(Invoice.created_at.desc()).limit(5).all() if customer else []
    services = db.query(Service).filter(Service.customer_id == customer.id).all() if customer else []
    orders = db.query(Order).filter(Order.customer_id == customer.id).order_by(Order.created_at.desc()).limit(5).all() if customer else []
    tickets = db.query(Ticket).filter(Ticket.customer_id == customer.id).order_by(Ticket.created_at.desc()).limit(5).all() if customer else []
    return templates.TemplateResponse("client/dashboard.html", {
        "request": request, "user": user, "customer": customer,
        "invoices": invoices, "services": services, "orders": orders, "tickets": tickets,
    })


# ---------- Services ----------
@router.get("/services", response_class=HTMLResponse)
def client_services(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    services = db.query(Service).options(joinedload(Service.product)).filter(Service.customer_id == customer.id).all() if customer else []
    return templates.TemplateResponse("client/services.html", {"request": request, "user": user, "customer": customer, "services": services})


# ---------- Invoices ----------
@router.get("/invoices", response_class=HTMLResponse)
def client_invoices(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    invoices = db.query(Invoice).filter(Invoice.customer_id == customer.id).order_by(Invoice.created_at.desc()).all() if customer else []
    return templates.TemplateResponse("client/invoices.html", {"request": request, "user": user, "customer": customer, "invoices": invoices})


@router.get("/invoices/{invoice_id}", response_class=HTMLResponse)
def client_invoice_detail(invoice_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    invoice = db.query(Invoice).options(joinedload(Invoice.items)).filter(Invoice.id == invoice_id, Invoice.customer_id == customer.id).first()
    if not invoice:
        return HTMLResponse("Invoice not found", status_code=404)
    return templates.TemplateResponse("client/invoice_detail.html", {"request": request, "user": user, "customer": customer, "invoice": invoice})


@router.post("/invoices/{invoice_id}/pay")
def client_invoice_pay(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.customer_id == customer.id).first()
    if not invoice:
        return HTMLResponse("Invoice not found", status_code=404)
    if invoice.status == "paid":
        return RedirectResponse(url=f"/client/invoices/{invoice_id}", status_code=status.HTTP_302_FOUND)
    amount = invoice.total - invoice.amount_paid
    if customer and customer.credit_balance >= amount:
        customer.credit_balance -= amount
        invoice.amount_paid = invoice.total
        invoice.status = "paid"
        invoice.paid_at = datetime.utcnow()
        db.add(Transaction(customer_id=customer.id, invoice_id=invoice.id, type="payment", amount=amount, currency=invoice.currency, status="completed", gateway="credit"))
        db.commit()
    return RedirectResponse(url=f"/client/invoices/{invoice_id}", status_code=status.HTTP_302_FOUND)


# ---------- Orders ----------
@router.get("/orders", response_class=HTMLResponse)
def client_orders(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    orders = db.query(Order).options(joinedload(Order.items)).filter(Order.customer_id == customer.id).order_by(Order.created_at.desc()).all() if customer else []
    return templates.TemplateResponse("client/orders.html", {"request": request, "user": user, "customer": customer, "orders": orders})


@router.get("/orders/create", response_class=HTMLResponse)
def client_order_create_page(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    products = db.query(Product).options(joinedload(Product.pricing)).filter(Product.is_active == True).all()
    return templates.TemplateResponse("client/order_form.html", {"request": request, "user": user, "customer": customer, "products": products})


@router.post("/orders/create")
def client_order_create(
    product_id: str = Form(...),
    pricing_id: str = Form(""),
    quantity: str = Form("1"),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    customer = _get_customer(db, user)
    pid = int(product_id)
    qty = int(quantity)
    product = db.query(Product).filter(Product.id == pid).first()
    if not product:
        return HTMLResponse("Product not found", status_code=404)
    pricing = None
    unit_price = Decimal("0.00")
    if pricing_id:
        pricing = db.query(ProductPricing).filter(ProductPricing.id == int(pricing_id)).first()
        if pricing:
            unit_price = pricing.price
    else:
        pr = db.query(ProductPricing).filter(ProductPricing.product_id == pid).first()
        if pr:
            unit_price = pr.price
            pricing = pr
    total = unit_price * qty
    order = Order(order_number=f"ORD-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}", customer_id=customer.id,
                  status="pending", subtotal=total, total=total, currency=pricing.currency if pricing else "USD")
    db.add(order)
    db.commit()
    db.refresh(order)
    item = OrderItem(order_id=order.id, product_id=pid, pricing_id=int(pricing_id) if pricing_id else None,
                     quantity=qty, unit_price=unit_price, total=total)
    db.add(item)
    db.commit()
    # Create invoice
    inv = Invoice(invoice_number=f"INV-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}", customer_id=customer.id,
                  order_id=order.id, status="unpaid", subtotal=total, total=total, currency=order.currency,
                  due_date=datetime.utcnow())
    db.add(inv)
    db.commit()
    inv_item = InvoiceItem(invoice_id=inv.id, description=product.name, quantity=qty, unit_price=unit_price, total=total)
    db.add(inv_item)
    db.commit()
    return RedirectResponse(url="/client/orders", status_code=status.HTTP_302_FOUND)


# ---------- Support Tickets ----------
@router.get("/support", response_class=HTMLResponse)
def client_support(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    tickets = db.query(Ticket).filter(Ticket.customer_id == customer.id).order_by(Ticket.created_at.desc()).all() if customer else []
    return templates.TemplateResponse("client/support.html", {"request": request, "user": user, "customer": customer, "tickets": tickets})


@router.get("/support/create", response_class=HTMLResponse)
def client_ticket_create_page(request: Request, user: User = Depends(require_user)):
    return templates.TemplateResponse("client/support_create.html", {"request": request, "user": user})


@router.post("/support/create")
def client_ticket_create(
    subject: str = Form(...),
    message: str = Form(...),
    priority: str = Form("normal"),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    customer = _get_customer(db, user)
    ticket = Ticket(ticket_number=f"TKT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}", customer_id=customer.id,
                    subject=subject, status="open", priority=priority)
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    reply = TicketReply(ticket_id=ticket.id, user_id=user.id, message=message)
    db.add(reply)
    db.commit()
    return RedirectResponse(url="/client/support", status_code=status.HTTP_302_FOUND)


@router.get("/support/{ticket_id}", response_class=HTMLResponse)
def client_ticket_detail(ticket_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    ticket = db.query(Ticket).options(joinedload(Ticket.replies)).filter(Ticket.id == ticket_id, Ticket.customer_id == customer.id).first()
    if not ticket:
        return HTMLResponse("Ticket not found", status_code=404)
    return templates.TemplateResponse("client/ticket_detail.html", {"request": request, "user": user, "customer": customer, "ticket": ticket})


@router.post("/support/{ticket_id}/reply")
def client_ticket_reply(
    ticket_id: int,
    message: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    customer = _get_customer(db, user)
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.customer_id == customer.id).first()
    if not ticket:
        return HTMLResponse("Ticket not found", status_code=404)
    reply = TicketReply(ticket_id=ticket_id, user_id=user.id, message=message)
    db.add(reply)
    db.commit()
    return RedirectResponse(url=f"/client/support/{ticket_id}", status_code=status.HTTP_302_FOUND)


# ---------- Profile ----------
@router.get("/profile", response_class=HTMLResponse)
def client_profile(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    customer = _get_customer(db, user)
    return templates.TemplateResponse("client/profile.html", {"request": request, "user": user, "customer": customer})


@router.post("/profile")
def client_profile_update(
    company_name: str = Form(""),
    phone: str = Form(""),
    address_line1: str = Form(""),
    city: str = Form(""),
    state: str = Form(""),
    postal_code: str = Form(""),
    country: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    customer = _get_customer(db, user)
    if customer:
        customer.company_name = company_name or None
        customer.phone = phone or None
        customer.address_line1 = address_line1 or None
        customer.city = city or None
        customer.state = state or None
        customer.postal_code = postal_code or None
        customer.country = country or None
        db.commit()
    return RedirectResponse(url="/client/profile", status_code=status.HTTP_302_FOUND)
