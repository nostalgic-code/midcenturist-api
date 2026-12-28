import hmac
from datetime import datetime, timezone
from flask import Blueprint, g, request, jsonify, current_app
from werkzeug.security import check_password_hash, generate_password_hash
from app.extensions import db, limiter
from app.models import Product, Order, Subscriber, Review, Enquiry, AdminPassword
from app.utils.security import generate_admin_token, require_admin

admin_auth_bp = Blueprint("admin_auth", __name__)


def _password_ok(email: str, password: str) -> bool:
    """A password changed in the CMS wins; otherwise use ADMIN_PASSWORD."""
    saved = db.session.get(AdminPassword, email)
    if saved:
        return check_password_hash(saved.password_hash, password)
    expected = current_app.config.get("ADMIN_PASSWORD", "")
    return bool(expected) and hmac.compare_digest(password.encode(), expected.encode())


@admin_auth_bp.post("/login")
@limiter.limit("5 per minute")
def admin_login():
    """
    POST /api/admin/login
    Body: { "email": "...", "password": "..." }
    Returns: { "token": "jwt...", "expires_in": 86400 }
    """
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    expected_email = current_app.config.get("ADMIN_EMAIL", "").strip().lower()
    expected_password = current_app.config.get("ADMIN_PASSWORD", "")

    if not expected_email or not expected_password:
        return jsonify({"error": "Admin credentials not configured"}), 500

    # Constant-time comparison to prevent timing attacks
    email_match = hmac.compare_digest(email.encode(), expected_email.encode())
    password_match = _password_ok(expected_email, password)

    if not email_match or not password_match:
        return jsonify({"error": "Invalid email or password"}), 401

    token = generate_admin_token(email)
    return jsonify({"token": token, "expires_in": 86400})


@admin_auth_bp.post("/password")
@limiter.limit("5 per minute")
@require_admin
def admin_change_password():
    """
    POST /api/admin/password
    Body: { "current_password": "...", "new_password": "..." }
    """
    data = request.get_json(silent=True) or {}
    new_password = data.get("new_password") or ""

    if not _password_ok(g.admin_email, data.get("current_password") or ""):
        return jsonify({"error": "Current password is incorrect"}), 403
    if len(new_password) < 8:
        return jsonify({"error": "New password must be at least 8 characters"}), 422

    saved = db.session.get(AdminPassword, g.admin_email) or AdminPassword(email=g.admin_email)
    saved.password_hash = generate_password_hash(new_password)
    db.session.add(saved)
    db.session.commit()
    return jsonify({"message": "Password changed"})


@admin_auth_bp.get("/dashboard")
@require_admin
def admin_dashboard():
    """
    GET /api/admin/dashboard
    Returns flat stats object matching CMS DashboardStats interface.
    """
    live_products = Product.query.filter_by(status="live").count()
    draft_products = Product.query.filter_by(status="draft").count()
    sold_products = Product.query.filter_by(status="sold").count()

    # Orders created this month
    now = datetime.now(timezone.utc)
    first_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    orders_this_month = Order.query.filter(Order.created_at >= first_of_month).count()
    pending_orders = Order.query.filter_by(status="pending").count()

    total_subscribers = Subscriber.query.filter_by(is_active=True).count()
    pending_reviews = Review.query.filter_by(is_approved=False).count()

    unread_enquiries = Enquiry.query.filter_by(status="unread").count()

    # Drafts created from Instagram
    drafts_from_instagram = Product.query.filter(
        Product.status == "draft",
        Product.instagram_post_id.isnot(None),
    ).count()

    return jsonify({
        "live_products": live_products,
        "draft_products": draft_products,
        "sold_products": sold_products,
        "orders_this_month": orders_this_month,
        "pending_orders": pending_orders,
        "total_subscribers": total_subscribers,
        "pending_reviews": pending_reviews,
        "unread_enquiries": unread_enquiries,
        "drafts_from_instagram": drafts_from_instagram,
    })
