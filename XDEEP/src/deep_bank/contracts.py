"""The only values visible to a classifier, independent of generator labels."""
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re

INPUT_FIELDS = (
    "booked_date", "counterparty_name", "amount", "currency",
    "transaction_type", "description", "message",
)
TEXT_FIELDS = ("counterparty_name", "transaction_type", "description", "message")


@dataclass(frozen=True)
class ModelInputs:
    booked_date: str
    counterparty_name: str
    amount: str | None
    currency: str
    transaction_type: str
    description: str
    message: str

    def __post_init__(self):
        if not isinstance(self.booked_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.booked_date):
            raise ValueError("booked_date must be an ISO calendar date")
        date.fromisoformat(self.booked_date)
        if not isinstance(self.currency, str) or not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("currency must be a three-letter uppercase code")
        for field in TEXT_FIELDS:
            if not isinstance(getattr(self, field), str):
                raise ValueError(f"{field} must be a string, empty when missing")
        if self.amount is not None:
            if not isinstance(self.amount, str):
                raise ValueError("amount must be a decimal string or null, never a float")
            try:
                value = Decimal(self.amount)
                if not value.is_finite() or value != value.quantize(Decimal("0.01")):
                    raise ValueError("amount must be finite with at most two decimal places")
            except InvalidOperation as error:
                raise ValueError("invalid decimal amount") from error
            object.__setattr__(self, "amount", format(value, ".2f"))

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict) or set(payload) != set(INPUT_FIELDS):
            raise ValueError("model inputs must contain exactly the seven allowed fields")
        return cls(**payload)
