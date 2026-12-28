from flask import Blueprint, request, jsonify
from app.extensions import db, limiter
from app.models import Enquiry
from app.utils.validators import is_valid_email, sanitise_string

enquiries_bp = Blueprint("enquiries", __name__)


@enquiries_bp.post("/enquiries")
@limiter.limit("3 per minute")
def create_enquiry():
    """
    POST /api/enquiries — website contact form.
    Body: { name, email, message, phone?, subject? }
    """
    data = request.get_json(silent=True) or {}
    name = sanitise_string(data.get("name"), 255)
    email = (sanitise_string(data.get("email"), 255) or "").lower()
    message = sanitise_string(data.get("message"), 5000)
    subject = sanitise_string(data.get("subject"), 100)

    errors = []
    if not name:
        errors.append("name is required")
    if not is_valid_email(email):
        errors.append("email is invalid")
    if not message:
        errors.append("message is required")
    if errors:
        return jsonify({"errors": errors}), 422

    db.session.add(Enquiry(
        name=name,
        email=email,
        phone=sanitise_string(data.get("phone"), 20),
        message=f"{subject}\n\n{message}" if subject else message,
    ))
    db.session.commit()
    return jsonify({"message": "Enquiry received"}), 201
