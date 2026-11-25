import json
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from core.security import redactor


def require(condition: bool, message: str) -> None:
    """Avoid assertion rewriting leaking private actual/expected values."""
    if not condition:
        raise AssertionError(message)


def money(text: str) -> Decimal:
    # Both numeric data attributes and rendered Russian money; never use binary floats.
    cleaned = re.sub(r'(?:руб\.?|₽|RUB)', '', str(text), flags=re.IGNORECASE)
    normalized = re.sub(r'[\s\u00a0\u202f]', '', cleaned).replace('−', '-').replace(',', '.')
    try:
        result = Decimal(normalized)
    except InvalidOperation:
        raise AssertionError('Invalid monetary value on page') from None
    require(result.is_finite() and result >= 0, 'Money must be finite and nonnegative')
    return result.quantize(Decimal('0.01'))


@dataclass(frozen=True, repr=False)
class Account:
    email: str
    password: str
    name: str = ''

    def __post_init__(self):
        redactor.register(self.email, self.password, self.name)
        require(bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', self.email)),
                'Account identifier must be an email address')
        require(bool(self.password), 'Account password is required')

    def __repr__(self):
        return 'Account(U1, [REDACTED])'

    @classmethod
    def load(cls, path):
        email, password = os.getenv('SHOP_EMAIL'), os.getenv('SHOP_PASSWORD')
        if email or password:
            require(bool(email and password), 'Set both SHOP_EMAIL and SHOP_PASSWORD')
            return cls(email, password, os.getenv('SHOP_NAME', ''))
        require(path.is_file(), 'BLOCKED: dedicated imodern account missing. Set SHOP_EMAIL / '
                'SHOP_PASSWORD or run python -m core.bootstrap to save an EXISTING account.')
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            require(data.pop('site', None) == 'imodern.ru', 'Account file belongs to another site')
            return cls(**data)
        except (ValueError, TypeError):
            raise AssertionError('Invalid private account file (contents withheld)') from None


@dataclass(frozen=True)
class Product:
    name: str
    path: str
    product_id: str
    search: str
    unit_price: Decimal
    quantity: int
    variant: str
    description: str

    def __post_init__(self):
        require(bool(re.fullmatch(r'/product/[a-z0-9-]+/', self.path)), 'Invalid product path')
        require(self.product_id.isdigit(), 'Product ID must be numeric')
        require(type(self.quantity) is int and 1 <= self.quantity <= 10,
                'Product quantity must be 1..10')
        require(self.unit_price.is_finite() and self.unit_price > 0, 'Invalid expected unit price')


@dataclass(frozen=True)
class ShopData:
    product: Product
    delivery_id: str
    shipping: str
    payment_id: str
    payment: str
    shipping_cost: Decimal

    @property
    def subtotal(self):
        return self.product.unit_price * self.product.quantity

    @property
    def total(self):
        return self.subtotal + self.shipping_cost

    @classmethod
    def load(cls, path):
        data = json.loads(path.read_text(encoding='utf-8'))
        data['product']['unit_price'] = money(data['product']['unit_price'])
        data['product'] = Product(**data['product'])
        data['shipping_cost'] = money(data['shipping_cost'])
        # Only the observed pickup + non-bank payment combination is supported.
        require(data['delivery_id'] == '5' and data['payment_id'] == '2',
                'This scenario supports warehouse pickup + cash only')
        return cls(**data)


@dataclass(frozen=True, repr=False)
class Recipient:
    name: str
    phone: str
    email: str
    comment: str = field(default='', repr=False)

    def __post_init__(self):
        redactor.register(self.name, self.phone, self.email, self.comment,
                          re.sub(r'\D', '', self.phone))
        require(bool(self.name.strip()), 'Order recipient name is required')
        require(bool(re.fullmatch(r'\+7\d{10}', self.phone)), 'Recipient phone must be +7 and 10 digits')
        require(bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', self.email)),
                'Recipient email is invalid')

    def __repr__(self):
        return 'Recipient([REDACTED])'

    @classmethod
    def load(cls, path):
        require(path.is_file(), 'BLOCKED: private ORDER_FILE with agreed recipient is missing')
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            require(data.pop('site', None) == 'imodern.ru', 'Recipient file belongs to another site')
            return cls(**data)
        except (ValueError, TypeError):
            raise AssertionError('Invalid private recipient file (contents withheld)') from None
