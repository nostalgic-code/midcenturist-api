"""
Run the API on this computer with made-up sample data and no PostgreSQL.

    venv/Scripts/python run_local.py

Everything lives in local_data/local.db (git-ignored). Delete that file to start
again. DATABASE_URL and the keys in .env are deliberately ignored, so this can
never reach the real database, Instagram or email.
"""
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "local_data"
DATA.mkdir(exist_ok=True)
PORT = int(os.environ.get("PORT", 5055))

# Test values for this computer only - never use them on Render.
os.environ.update({
    "FLASK_ENV": "development",
    "DATABASE_URL": f"sqlite:///{(DATA / 'local.db').as_posix()}",
    "SECRET_KEY": "local-only-secret-key-not-for-production",
    "ADMIN_JWT_SECRET": "local-only-jwt-secret-not-for-production",
    "ADMIN_EMAIL": "admin@midcenturist.test",
    "ADMIN_PASSWORD": "local-test-only",
    "ALLOWED_ORIGINS": "http://localhost:3000,http://localhost:3001,http://localhost:3100",
    "INSTAGRAM_ACCESS_TOKEN": "",
    "INSTAGRAM_BUSINESS_ACCOUNT_ID": "",
    "RESEND_API_KEY": "",
})

# The models use PostgreSQL column types; swap in SQLite equivalents before they load.
import sqlalchemy as sa  # noqa: E402
from sqlalchemy.dialects import postgresql  # noqa: E402

_DateTime = sa.DateTime


class LocalUUID(sa.types.TypeDecorator):
    impl = sa.String(36)
    cache_ok = True

    def __init__(self, as_uuid=True):
        super().__init__()

    def process_bind_param(self, value, dialect):
        return None if value is None else str(value)

    def process_result_value(self, value, dialect):
        return None if value is None else uuid.UUID(value)


class LocalDateTime(sa.types.TypeDecorator):
    impl = _DateTime
    cache_ok = True

    def __init__(self, timezone=False):
        super().__init__()

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


postgresql.UUID = LocalUUID
postgresql.JSONB = sa.JSON
sa.DateTime = LocalDateTime

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import (  # noqa: E402
    Category, Enquiry, Order, OrderItem, Product, ProductImage, ProductVariant, Subscriber, UpcomingItem,
)

CATEGORIES = [
    ("Living Room", "living-room", 15), ("Dining Room", "dining-room", 3), ("Bedroom", "bedroom", 1),
    ("Décor Elements", "decor-elements", 1), ("Creative Workspace", "creative-workspace", 2), ("Outdoor", "outdoor", 1),
]


def seed():
    now = datetime.now(timezone.utc)
    # Optional photos: put .jpg files in local_data/photos
    photos = sorted((DATA / "photos").glob("*.jpg"))
    n = 0

    def product(cat, status="live", **extra):
        nonlocal n
        n += 1
        price = 3750 + 750 * n
        badge = "New In" if n % 4 == 1 else "Sale" if n % 7 == 2 else None
        p = Product(
            name=f"Sample Piece {n}", slug=f"sample-{n}", category=cat, status=status, badge=badge,
            description="Made-up sample piece for testing.", era="1960s", material="Teak", year=1960 + n % 10,
            condition="Very Good", is_featured=n % 3 == 0, created_at=now - timedelta(hours=n), **extra,
        )
        p.variants.append(ProductVariant(
            price=price, sale_price=price - 500 if badge == "Sale" else None, stock_qty=1, is_available=status == "live",
        ))
        if photos:
            photo = photos[n % len(photos)]
            p.images.append(ProductImage(
                data=photo.read_bytes(), content_type="image/jpeg", filename=photo.name, alt_text=p.name, is_primary=True,
            ))
        db.session.add(p)
        return p

    first = None
    for name, slug, count in CATEGORIES:
        cat = Category(name=name, slug=slug)
        db.session.add(cat)
        for _ in range(count):
            p = product(cat)
            first = first or p
    product(cat, "draft")
    product(cat, "sold", sold_at=now - timedelta(days=5), archive_at=now + timedelta(days=25))
    product(cat, "archived", sold_at=now - timedelta(days=60), archive_at=now - timedelta(days=30))
    db.session.flush()

    order = Order(
        order_number="MCR-SAMPLE-0001", fulfillment_type="shipping", total_amount=first.variants[0].price,
        billing_address={"name": "Sample Customer", "email": "customer@example.com", "phone": "010 000 0000"},
        shipping_address={"address_line1": "1 Sample Street", "city": "Johannesburg", "province": "Gauteng", "postal_code": "2000"},
    )
    order.items.append(OrderItem(
        product_variant_id=first.variants[0].id, quantity=1, price_at_purchase=first.variants[0].price,
        product_snapshot={"product_name": first.name},
    ))
    db.session.add_all([
        order,
        Subscriber(email="subscriber@example.com", first_name="Sample", last_name="Subscriber", area="Sandton", source="footer"),
        Enquiry(name="Sample Visitor", email="visitor@example.com", message="Is Sample Piece 3 still available?"),
        UpcomingItem(name="Sample Sideboard", description="Being restored", estimated_price=12000, status="in-restoration"),
    ])
    db.session.commit()


app = create_app()
with app.app_context():
    db.create_all()
    if not Category.query.first():
        seed()

if __name__ == "__main__":
    app.run(port=PORT, debug=True)
