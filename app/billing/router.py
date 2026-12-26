"""Payment routes for processing payments and refunds."""

from decimal import Decimal
from datetime import datetime

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import require_user, require_admin
from app.database import get_db
from app.models.user import User
from app.models.customer import Customer
from app.models.billing import Invoice, Transaction
from app.billing.payments import gateway_registry

router = APIRouter(prefix="/payments", tags=["payments"])

templates = Jinja2Templates(directory="templates")


def _get_customer(db, user):
    return db.query(Customer).filter(Customer.user_id == user.id).first()


# ---------- Customer: Pay invoice ----------
@router.post("/invoice/{invoice_id}/pay")
def pay_invoice(
    invoice_id: int,
    gateway: str = Form("manual"),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    customer = _get_customer(db, user)
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.customer_id == customer.id).first()
    if not invoice:
        return HTMLResponse("Invoice not found", status_code=404)
    if invoice.status == "paid":
        return RedirectResponse(url=f"/client/invoices/{invoice_id}", status_code=status.HTTP_302_FOUND)

    amount = invoice.total - invoice.amount_paid
    if amount <= 0:
        return RedirectResponse(url=f"/client/invoices/{invoice_id}", status_code=status.HTTP_302_FOUND)

    # Process through gateway
    result = gateway_registry.charge(gateway, amount, invoice.currency, f"Invoice {invoice.invoice_number}",
                                     metadata={"invoice_id": invoice.id, "customer_id": customer.id})

    if result.success:
        invoice.amount_paid += amount
        if invoice.amount_paid >= invoice.total:
            invoice.status = "paid"
            invoice.paid_at = datetime.utcnow()
        db.add(Transaction(
            customer_id=customer.id,
            invoice_id=invoice.id,
            type="payment",
            amount=amount,
            currency=invoice.currency,
            status="completed" if result.status == "completed" else "pending",
            gateway=gateway,
            gateway_transaction_id=result.transaction_id,
        ))
        db.commit()
    return RedirectResponse(url=f"/client/invoices/{invoice_id}", status_code=status.HTTP_302_FOUND)


# ---------- Admin: Refund ----------
@router.post("/admin/transaction/{transaction_id}/refund")
def refund_transaction(
    transaction_id: int,
    amount: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    tx = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not tx:
        return HTMLResponse("Transaction not found", status_code=404)
    refund_amount = Decimal(amount) if amount else tx.amount
    result = gateway_registry.refund(tx.gateway or "manual", tx.gateway_transaction_id or str(tx.id), refund_amount)
    if result.success:
        refund_tx = Transaction(
            customer_id=tx.customer_id,
            invoice_id=tx.invoice_id,
            type="refund",
            amount=refund_amount,
            currency=tx.currency,
            status="completed",
            gateway=tx.gateway,
            gateway_transaction_id=result.transaction_id,
        )
        db.add(refund_tx)
        # Update invoice paid amount
        if tx.invoice_id:
            inv = db.query(Invoice).filter(Invoice.id == tx.invoice_id).first()
            if inv:
                inv.amount_paid -= refund_amount
                if inv.amount_paid <= 0:
                    inv.status = "unpaid"
                    inv.paid_at = None
        db.commit()
    return RedirectResponse(url="/admin/transactions", status_code=status.HTTP_302_FOUND)
