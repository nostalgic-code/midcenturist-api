from flask import Flask
from config import config
from app.extensions import db, migrate, cors, limiter, talisman
from werkzeug.middleware.proxy_fix import ProxyFix
import os


def create_app(config_name: str = None) -> Flask:
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    app = Flask(__name__)
    app.config.from_object(config[config_name])

    # Call init_app for production fixes (postgres:// → postgresql://)
    if hasattr(config[config_name], "init_app"):
        config[config_name].init_app(app)

    # Render terminates HTTPS in front of the app: trust its proxy headers so image
    # URLs come out as https:// and rate limits apply per visitor, not to everyone.
    if not app.debug:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=0)

    # Extensions
    db.init_app(app)
    migrate.init_app(app, db)

    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["ALLOWED_ORIGINS"]}},
        supports_credentials=True,
    )

    limiter.init_app(app)

    # Security headers — relaxed for API (no CSP needed, no HTML responses)
    talisman.init_app(
        app,
        force_https=not app.debug,
        content_security_policy=False,
        strict_transport_security=not app.debug,
        referrer_policy="strict-origin-when-cross-origin",
    )

    # Register blueprints
    from app.routes.products import products_bp
    from app.routes.categories import categories_bp
    from app.routes.cart import cart_bp
    from app.routes.orders import orders_bp
    # from app.routes.payments import payments_bp  # TODO: Enable after payment gateway is decided
    from app.routes.newsletter import newsletter_bp, reviews_bp
    from app.routes.enquiries import enquiries_bp
    from app.routes.images import images_bp
    from app.routes.admin.products import admin_products_bp
    from app.routes.admin.orders import admin_orders_bp, admin_categories_bp, admin_instagram_bp, admin_reviews_bp
    from app.routes.admin.auth import admin_auth_bp
    from app.routes.admin.subscribers import admin_subscribers_bp
    from app.routes.admin.upcoming import admin_upcoming_bp
    from app.routes.admin.enquiries import admin_enquiries_bp

    app.register_blueprint(products_bp, url_prefix="/api")
    app.register_blueprint(categories_bp, url_prefix="/api")
    app.register_blueprint(cart_bp, url_prefix="/api")
    app.register_blueprint(orders_bp, url_prefix="/api")
    # app.register_blueprint(payments_bp, url_prefix="/api/payments")  # TODO: Enable after payment gateway is decided
    app.register_blueprint(newsletter_bp, url_prefix="/api")
    app.register_blueprint(reviews_bp, url_prefix="/api")
    app.register_blueprint(enquiries_bp, url_prefix="/api")
    app.register_blueprint(images_bp, url_prefix="/api")
    app.register_blueprint(admin_auth_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_products_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_orders_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_categories_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_instagram_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_reviews_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_subscribers_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_upcoming_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_enquiries_bp, url_prefix="/api/admin")

    # Health check
    @app.get("/api/health")
    def health():
        return {"status": "ok", "env": config_name}

    return app
