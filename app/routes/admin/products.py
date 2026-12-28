from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify
from app.extensions import db, limiter
from app.models import Product, ProductVariant, ProductImage, Category, archive_expired_sales
from app.utils.security import require_admin
from app.utils.text import unique_product_slug
from app.utils.validators import validate_product, sanitise_string

admin_products_bp = Blueprint("admin_products", __name__)


def _set_sold(product):
    product.sold_at = datetime.now(timezone.utc)
    product.archive_at = product.sold_at + timedelta(days=30)
    for variant in product.variants:
        variant.is_available = False


@admin_products_bp.get("/products")
@require_admin
def admin_list_products():
    """GET /api/admin/products — all products, all statuses."""
    archive_expired_sales()
    q = Product.query

    status = request.args.get("status")
    if status:
        q = q.filter(Product.status == status)

    category_slug = request.args.get("category")
    if category_slug:
        cat = Category.query.filter_by(slug=category_slug).first()
        if cat:
            q = q.filter(Product.category_id == cat.id)

    search = request.args.get("search")
    if search:
        q = q.filter(Product.name.ilike(f"%{search}%"))

    sort = request.args.get("sort", "newest")
    if sort == "newest":
        q = q.order_by(Product.created_at.desc())
    elif sort == "price-high":
        q = q.outerjoin(ProductVariant).order_by(ProductVariant.price.desc())
    elif sort == "price-low":
        q = q.outerjoin(ProductVariant).order_by(ProductVariant.price.asc())
    elif sort == "name":
        q = q.order_by(Product.name.asc())

    page = max(1, int(request.args.get("page", 1)))
    limit = min(50, int(request.args.get("limit", 20)))
    total = q.count()
    products = q.offset((page - 1) * limit).limit(limit).all()

    return jsonify({
        "products": [p.to_dict() for p in products],
        "total": total,
        "page": page,
        "limit": limit,
    })


@admin_products_bp.get("/products/<string:product_id>")
@require_admin
def admin_get_product(product_id: str):
    """GET /api/admin/products/:id — single product by UUID."""
    product = Product.query.filter_by(id=product_id).first()
    if not product:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(product.to_dict(include_reviews=True))


@admin_products_bp.post("/products")
@require_admin
def admin_create_product():
    """POST /api/admin/products"""
    data = request.get_json(silent=True) or {}
    errors = validate_product(data)
    if errors:
        return jsonify({"errors": errors}), 422

    category_id = None
    if data.get("category_id"):
        cat = Category.query.filter_by(id=data["category_id"]).first()
        if cat:
            category_id = cat.id

    product = Product(
        name=sanitise_string(data["name"], 255),
        slug=unique_product_slug(data["name"]),
        description=sanitise_string(data.get("description"), 10000),
        category_id=category_id,
        era=sanitise_string(data.get("era"), 100),
        material=sanitise_string(data.get("material"), 255),
        year=data.get("year"),
        condition=data.get("condition"),
        status=data.get("status", "draft"),
        badge=data.get("badge"),
        is_featured=bool(data.get("is_featured", False)),
        is_unique=bool(data.get("is_unique", False)),
        instagram_post_id=sanitise_string(data.get("instagram_post_id"), 255),
        instagram_post_url=sanitise_string(data.get("instagram_post_url"), 500),
    )
    db.session.add(product)
    db.session.flush()

    # Create variants
    variants = data.get("variants", [])
    if not variants and data.get("price") is not None:
        # Single-price product — create a default variant
        variants = [{"price": data["price"], "sale_price": data.get("sale_price")}]

    for v_data in variants:
        variant = ProductVariant(
            product_id=product.id,
            name=sanitise_string(v_data.get("name"), 255),
            price=float(v_data.get("price", 0)),
            sale_price=float(v_data["sale_price"]) if v_data.get("sale_price") else None,
            sku=sanitise_string(v_data.get("sku"), 100),
            stock_qty=int(v_data.get("stock_qty", 1)),
        )
        db.session.add(variant)

    db.session.commit()
    return jsonify(product.to_dict()), 201


@admin_products_bp.put("/products/<string:product_id>")
@require_admin
def admin_update_product(product_id: str):
    """PUT /api/admin/products/:id"""
    product = Product.query.filter_by(id=product_id).first()
    if not product:
        return jsonify({"error": "Product not found"}), 404

    data = request.get_json(silent=True) or {}
    errors = validate_product(data, is_update=True)
    if errors:
        return jsonify({"errors": errors}), 422

    # Updatable fields
    updatable = [
        "name", "description", "era", "material", "year", "condition",
        "badge", "is_featured", "is_unique", "instagram_post_id",
        "instagram_post_url", "status",
    ]
    for field in updatable:
        if field in data:
            setattr(product, field, data[field])

    if "category_id" in data:
        cat = Category.query.filter_by(id=data["category_id"]).first()
        product.category_id = cat.id if cat else None

    # Single-price products: price and sale_price live on the default variant
    if data.get("price") is not None or "sale_price" in data:
        variant = product.variants[0] if product.variants else None
        if variant is None and data.get("price") is not None:
            variant = ProductVariant(price=float(data["price"]), stock_qty=1)
            product.variants.append(variant)
        if variant is not None:
            if data.get("price") is not None:
                variant.price = float(data["price"])
            if "sale_price" in data:
                variant.sale_price = float(data["sale_price"]) if data["sale_price"] else None

    # Handle sold status automatically
    if product.status == "sold" and not product.sold_at:
        _set_sold(product)
    elif data.get("status") in ("live", "draft") and product.sold_at:
        # Back on sale after being marked sold
        product.sold_at = None
        product.archive_at = None
        for variant in product.variants:
            variant.stock_qty = max(variant.stock_qty or 0, 1)
            variant.is_available = True

    db.session.commit()
    return jsonify(product.to_dict())


@admin_products_bp.post("/products/<string:product_id>/mark-sold")
@require_admin
def admin_mark_sold(product_id: str):
    """POST /api/admin/products/:id/mark-sold"""
    product = Product.query.filter_by(id=product_id).first()
    if not product:
        return jsonify({"error": "Product not found"}), 404

    product.status = "sold"
    _set_sold(product)

    db.session.commit()
    return jsonify(product.to_dict())


@admin_products_bp.delete("/products/<string:product_id>")
@require_admin
def admin_delete_product(product_id: str):
    """DELETE /api/admin/products/:id — soft delete by default."""
    product = Product.query.filter_by(id=product_id).first()
    if not product:
        return jsonify({"error": "Product not found"}), 404

    permanent = request.args.get("permanent") == "true"
    if permanent:
        db.session.delete(product)
    else:
        product.status = "archived"

    db.session.commit()
    return jsonify({"message": "Product deleted" if permanent else "Product archived"})


ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB


@admin_products_bp.post("/products/<string:product_id>/images")
@require_admin
def admin_upload_image(product_id: str):
    """POST /api/admin/products/:id/images — store image in PostgreSQL."""
    product = Product.query.filter_by(id=product_id).first()
    if not product:
        return jsonify({"error": "Product not found"}), 404

    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "No file selected"}), 400

    content_type = file.content_type or "application/octet-stream"
    if content_type not in ALLOWED_IMAGE_TYPES:
        return jsonify({"error": f"File type not allowed. Accepted: JPEG, PNG, WebP, GIF"}), 400

    file_data = file.read()
    if len(file_data) > MAX_IMAGE_SIZE:
        return jsonify({"error": "File too large. Maximum size is 10 MB"}), 400

    # First image is primary by default
    is_primary = len(product.images) == 0
    sort_order = len(product.images)

    image = ProductImage(
        product_id=product.id,
        data=file_data,
        content_type=content_type,
        filename=file.filename,
        alt_text=sanitise_string(request.form.get("alt_text"), 255),
        sort_order=sort_order,
        is_primary=is_primary,
    )
    db.session.add(image)
    db.session.commit()

    return jsonify(image.to_dict()), 201


@admin_products_bp.delete("/products/<string:product_id>/images/<string:image_id>")
@require_admin
def admin_delete_image(product_id: str, image_id: str):
    """DELETE /api/admin/products/:id/images/:imgId"""
    image = ProductImage.query.filter_by(id=image_id, product_id=product_id).first()
    if not image:
        return jsonify({"error": "Image not found"}), 404

    db.session.delete(image)
    db.session.commit()

    # If we deleted the primary, promote the next image
    product = Product.query.filter_by(id=product_id).first()
    if product and product.images and not any(i.is_primary for i in product.images):
        product.images[0].is_primary = True
        db.session.commit()

    return jsonify({"message": "Image deleted"})
