"""REST API router - compatible with original Paymenter API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import require_user, require_admin, get_current_user
from app.database import get_db
from app.models.user import User
from app.models.customer import Customer
from app.models.billing import Invoice, Order, Service, Transaction
from app.models.support import Ticket

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/me")
def api_me(user: User = Depends(require_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "is_admin": user.is_admin}


@router.get("/invoices")
def api_invoices(user: User = Depends(require_user), db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.user_id == user.id).first()
    if not customer:
        return []
    invoices = db.query(Invoice).filter(Invoice.customer_id == customer.id).all()
    return [
        {
            "id": inv.id,
            "invoice_number": inv.invoice_number,
            "status": inv.status,
            "total": float(inv.total),
            "amount_paid": float(inv.amount_paid),
            "currency": inv.currency,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
        }
        for inv in invoices
    ]


@router.get("/invoices/{invoice_id}")
def api_invoice_detail(invoice_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.user_id == user.id).first()
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.customer_id == customer.id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "status": invoice.status,
        "total": float(invoice.total),
        "amount_paid": float(invoice.amount_paid),
        "currency": invoice.currency,
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
    }


@router.get("/services")
def api_services(user: User = Depends(require_user), db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.user_id == user.id).first()
    if not customer:
        return []
    services = db.query(Service).filter(Service.customer_id == customer.id).all()
    return [
        {
            "id": svc.id,
            "service_name": svc.service_name,
            "status": svc.status,
            "next_due_date": svc.next_due_date.isoformat() if svc.next_due_date else None,
        }
        for svc in services
    ]


@router.get("/tickets")
def api_tickets(user: User = Depends(require_user), db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.user_id == user.id).first()
    if not customer:
        return []
    tickets = db.query(Ticket).filter(Ticket.customer_id == customer.id).all()
    return [
        {
            "id": t.id,
            "ticket_number": t.ticket_number,
            "subject": t.subject,
            "status": t.status,
            "priority": t.priority,
        }
        for t in tickets
    ]


@router.get("/admin/stats")
def api_admin_stats(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from app.models.customer import Customer
    from app.models.billing import Order, Invoice
    total_customers = db.query(Customer).count()
    total_orders = db.query(Order).count()
    total_invoices = db.query(Invoice).count()
    paid = db.query(Invoice).filter(Invoice.status == "paid").all()
    revenue = sum(float(i.total or 0) for i in paid)
    return {
        "total_customers": total_customers,
        "total_orders": total_orders,
        "total_invoices": total_invoices,
        "revenue": revenue,
    }
