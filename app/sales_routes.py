"""Flask routes for sales. Register with app.register_blueprint(sales_bp)
inside the shared application factory."""
from flask import Blueprint, Response, g, jsonify, request

from app.medicines import InsufficientStockError, MedicineNotFoundError
from app.sales import (
    InvalidSaleError,
    SaleNotFoundError,
    create_sale,
    format_receipt,
    get_receipt,
)

sales_bp = Blueprint("sales", __name__, url_prefix="/sales")


@sales_bp.post("")
def post_sale():
    """Body: {"items": [{"medicine_id": 1, "quantity": 2}, ...]}
    Any price or total sent by the browser is ignored."""
    data = request.get_json(silent=True) or {}
    # TODO(auth): g.user_id is set by the auth module once it is merged.
    user_id = g.get("user_id")
    try:
        sale_id = create_sale(data.get("items"), user_id=user_id)
    except InvalidSaleError as e:
        return jsonify(error=str(e)), 400
    except MedicineNotFoundError as e:
        return jsonify(error=str(e)), 404
    except InsufficientStockError as e:
        return jsonify(error=str(e)), 409
    return jsonify(get_receipt(sale_id)), 201


@sales_bp.get("/<int:sale_id>/receipt")
def receipt(sale_id):
    """JSON by default; add ?format=text for a printable plain-text receipt."""
    try:
        data = get_receipt(sale_id)
    except SaleNotFoundError as e:
        return jsonify(error=str(e)), 404
    if request.args.get("format") == "text":
        return Response(format_receipt(data), mimetype="text/plain")
    return jsonify(data)
