import csv
import io
import re
import unicodedata

from flask import Response


def slugify(text: str) -> str:
    """URL slug in plain ASCII: "Décor Elements" -> "decor-elements"."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^\w\s-]", "", text.lower().strip())
    return re.sub(r"[\s_-]+", "-", text).strip("-")


def unique_product_slug(name: str) -> str:
    from app.models import Product

    base = slugify(name) or "piece"
    slug = base
    counter = 1
    while Product.query.filter_by(slug=slug).first():
        slug = f"{base}-{counter}"
        counter += 1
    return slug


def _safe_cell(value):
    """Stop spreadsheet apps running text a visitor typed as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return "" if value is None else value


def csv_response(filename: str, header: list, rows) -> Response:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows([_safe_cell(v) for v in row] for row in rows)
    return Response(
        "\ufeff" + buf.getvalue(),  # BOM so Excel reads accents correctly
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
