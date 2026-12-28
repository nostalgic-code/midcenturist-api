from flask import Blueprint, request, jsonify
from app.extensions import db
from app.models import Subscriber
from app.utils.security import require_admin
from app.utils.text import csv_response

admin_subscribers_bp = Blueprint("admin_subscribers", __name__)


@admin_subscribers_bp.get("/subscribers")
@require_admin
def admin_list_subscribers():
    """
    GET /api/admin/subscribers
    Query params: status (active|inactive), search, area, page, limit
    """
    q = Subscriber.query

    status = request.args.get("status")
    if status == "active":
        q = q.filter(Subscriber.is_active.is_(True))
    elif status == "inactive":
        q = q.filter(Subscriber.is_active.is_(False))

    search = request.args.get("search")
    if search:
        like = f"%{search}%"
        q = q.filter(
            db.or_(
                Subscriber.email.ilike(like),
                Subscriber.first_name.ilike(like),
                Subscriber.last_name.ilike(like),
            )
        )

    area = request.args.get("area")
    if area:
        q = q.filter(Subscriber.area.ilike(f"%{area}%"))

    page = max(1, int(request.args.get("page", 1)))
    limit = min(50, int(request.args.get("limit", 20)))
    total = q.count()
    subscribers = (
        q.order_by(Subscriber.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return jsonify({
        "subscribers": [s.to_dict() for s in subscribers],
        "total": total,
        "active_count": Subscriber.query.filter_by(is_active=True).count(),
        "page": page,
        "limit": limit,
    })


@admin_subscribers_bp.get("/subscribers/export/csv")
@require_admin
def admin_export_subscribers():
    """GET /api/admin/subscribers/export/csv"""
    return csv_response("subscribers.csv", [
        "First name", "Last name", "Email", "Phone", "Area", "Status", "Subscribed",
    ], ([
        s.first_name, s.last_name, s.email, s.phone, s.area,
        "active" if s.is_active else "unsubscribed", s.subscribed_at.strftime("%Y-%m-%d"),
    ] for s in Subscriber.query.order_by(Subscriber.created_at.desc())))


@admin_subscribers_bp.delete("/subscribers/<string:subscriber_id>")
@require_admin
def admin_delete_subscriber(subscriber_id: str):
    """DELETE /api/admin/subscribers/:id"""
    subscriber = Subscriber.query.filter_by(id=subscriber_id).first()
    if not subscriber:
        return jsonify({"error": "Subscriber not found"}), 404

    db.session.delete(subscriber)
    db.session.commit()
    return jsonify({"message": "Subscriber deleted"})
