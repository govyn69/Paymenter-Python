"""Payment gateway abstraction and registry."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Optional, Any
from decimal import Decimal
import logging

logger = logging.getLogger("paymenter.payments")


@dataclass
class PaymentResult:
    success: bool
    transaction_id: Optional[str] = None
    amount: Decimal = Decimal("0.00")
    currency: str = "USD"
    status: str = "pending"  # pending, completed, failed
    message: str = ""
    raw_response: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PaymentGatewayConfig:
    gateway_id: str
    name: str
    is_active: bool = False
    config: Dict[str, Any] = field(default_factory=dict)


class PaymentGateway(ABC):
    """Base class for payment gateways."""

    gateway_id: str = "base"
    name: str = "Base Gateway"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

    @abstractmethod
    def charge(self, amount: Decimal, currency: str, description: str, metadata: Optional[Dict] = None) -> PaymentResult:
        """Charge a customer."""
        pass

    @abstractmethod
    def refund(self, transaction_id: str, amount: Optional[Decimal] = None) -> PaymentResult:
        """Refund a transaction."""
        pass

    def is_configured(self) -> bool:
        return bool(self.config)


class ManualGateway(PaymentGateway):
    """Manual/offline payment gateway - records payments without real processing."""

    gateway_id = "manual"
    name = "Manual Payment"

    def charge(self, amount: Decimal, currency: str, description: str, metadata: Optional[Dict] = None) -> PaymentResult:
        logger.info("Manual payment recorded: %s %s - %s", amount, currency, description)
        import uuid
        return PaymentResult(
            success=True,
            transaction_id=f"manual-{uuid.uuid4().hex[:12]}",
            amount=amount,
            currency=currency,
            status="completed",
            message="Manual payment recorded",
            raw_response={"method": "manual"},
        )

    def refund(self, transaction_id: str, amount: Optional[Decimal] = None) -> PaymentResult:
        logger.info("Manual refund recorded: %s", transaction_id)
        return PaymentResult(
            success=True,
            transaction_id=transaction_id,
            amount=amount or Decimal("0.00"),
            status="completed",
            message="Manual refund recorded",
        )


class StripeGateway(PaymentGateway):
    """Stripe payment gateway (requires stripe package)."""

    gateway_id = "stripe"
    name = "Stripe"

    def charge(self, amount: Decimal, currency: str, description: str, metadata: Optional[Dict] = None) -> PaymentResult:
        secret_key = self.config.get("secret_key", "")
        if not secret_key:
            return PaymentResult(
                success=False,
                amount=amount,
                currency=currency,
                status="failed",
                message="Stripe not configured",
            )
        try:
            import stripe  # type: ignore
            stripe.api_key = secret_key
            cents = int(amount * 100)
            intent = stripe.PaymentIntent.create(
                amount=cents,
                currency=currency.lower(),
                description=description,
                metadata=metadata or {},
            )
            return PaymentResult(
                success=True,
                transaction_id=intent.id,
                amount=amount,
                currency=currency,
                status="completed",
                message="Stripe payment succeeded",
                raw_response={"payment_intent": intent.id},
            )
        except Exception as e:
            logger.exception("Stripe charge failed: %s", e)
            return PaymentResult(
                success=False,
                amount=amount,
                currency=currency,
                status="failed",
                message=str(e),
            )

    def refund(self, transaction_id: str, amount: Optional[Decimal] = None) -> PaymentResult:
        try:
            import stripe  # type: ignore
            secret_key = self.config.get("secret_key", "")
            stripe.api_key = secret_key
            if amount:
                cents = int(amount * 100)
                refund = stripe.Refund.create(payment_intent=transaction_id, amount=cents)
            else:
                refund = stripe.Refund.create(payment_intent=transaction_id)
            return PaymentResult(
                success=True,
                transaction_id=transaction_id,
                amount=amount or Decimal("0.00"),
                status="completed",
                message="Stripe refund succeeded",
            )
        except Exception as e:
            logger.exception("Stripe refund failed: %s", e)
            return PaymentResult(
                success=False,
                transaction_id=transaction_id,
                status="failed",
                message=str(e),
            )


class GatewayRegistry:
    """Registry of available payment gateways."""

    def __init__(self):
        self._gateways: Dict[str, PaymentGateway] = {
            "manual": ManualGateway(),
            "stripe": StripeGateway(),
        }

    def get(self, gateway_id: str) -> Optional[PaymentGateway]:
        return self._gateways.get(gateway_id)

    def list(self) -> Dict[str, PaymentGateway]:
        return self._gateways

    def configure(self, gateway_id: str, config: Dict[str, Any]) -> bool:
        gw = self._gateways.get(gateway_id)
        if not gw:
            return False
        gw.config = config
        return True

    def charge(self, gateway_id: str, amount: Decimal, currency: str, description: str, metadata: Optional[Dict] = None) -> PaymentResult:
        gw = self._gateways.get(gateway_id)
        if not gw:
            return PaymentResult(success=False, amount=amount, currency=currency, status="failed", message="Gateway not found")
        return gw.charge(amount, currency, description, metadata)

    def refund(self, gateway_id: str, transaction_id: str, amount: Optional[Decimal] = None) -> PaymentResult:
        gw = self._gateways.get(gateway_id)
        if not gw:
            return PaymentResult(success=False, status="failed", message="Gateway not found")
        return gw.refund(transaction_id, amount)


gateway_registry = GatewayRegistry()
