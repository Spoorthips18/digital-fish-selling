"""Customer order creation and order management endpoints."""

import math
import sqlite3
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps

from flask import Blueprint, jsonify, request, session

from database import get_db_connection
from notification_helpers import create_notification


orders_bp = Blueprint("orders", __name__)


def role_required(role):
    """Require a logged-in account with the requested role."""
    def decorate(view_function):
        @wraps(view_function)
        def wrapped_view(*args, **kwargs):
            user_id = session.get("user_id")
            if user_id is None:
                return jsonify({"error": "Please log in first."}), 401
            connection = get_db_connection()
            try:
                user = connection.execute(
                    "SELECT role FROM users WHERE user_id = ?", (user_id,)
                ).fetchone()
            finally:
                connection.close()
            if user is None:
                session.clear()
                return jsonify({"error": "Account not found. Please log in again."}), 401
            if user["role"] != role:
                return jsonify({"error": f"A {role} account is required for this action."}), 403
            return view_function(*args, **kwargs)
        return wrapped_view
    return decorate


def serialize_order(connection, order):
    """Return an order with its line items and buyer contact details."""
    order_data = dict(order)
    items = connection.execute(
        """SELECT oi.order_item_id, oi.fish_id, fl.fish_name, fl.image_path, fl.pickup_location,
                  oi.quantity, oi.price, fl.fisherman_id, u.name AS fisherman_name
           FROM order_items AS oi
           JOIN fish_listings AS fl ON fl.fish_id = oi.fish_id
           JOIN users AS u ON u.user_id = fl.fisherman_id
           WHERE oi.order_id = ?
           ORDER BY oi.order_item_id""",
        (order_data["order_id"],),
    ).fetchall()
    order_data["items"] = [
        {
            **dict(item),
            "line_total": round(item["quantity"] * item["price"], 2),
        }
        for item in items
    ]
    buyer = connection.execute(
        "SELECT name AS customer_name, phone AS customer_phone FROM users WHERE user_id = ?",
        (order_data["customer_id"],),
    ).fetchone()
    order_data.update(dict(buyer))
    return order_data


def get_accessible_order(connection, order_id, user_id, role):
    """Find an order the customer owns or the fisherman is fulfilling."""
    order = connection.execute(
        "SELECT * FROM orders WHERE order_id = ?", (order_id,)
    ).fetchone()
    if order is None:
        return None
    if role == "customer" and order["customer_id"] == user_id:
        return order
    if role == "fisherman":
        item = connection.execute(
            """SELECT 1 FROM order_items AS oi
               JOIN fish_listings AS fl ON fl.fish_id = oi.fish_id
               WHERE oi.order_id = ? AND fl.fisherman_id = ? LIMIT 1""",
            (order_id, user_id),
        ).fetchone()
        if item is not None:
            return order
    return None


@orders_bp.post("/api/orders")
@role_required("customer")
def create_order():
    """Place an order for one fisherman's available listings."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return jsonify({"error": "Send an items array in a JSON object."}), 400
    requested_items = data["items"]
    if not requested_items or len(requested_items) > 50:
        return jsonify({"error": "An order must contain between 1 and 50 items."}), 400

    normalized_items = []
    seen_fish_ids = set()
    for item in requested_items:
        if not isinstance(item, dict):
            return jsonify({"error": "Each item must include fish_id and quantity."}), 400
        fish_id = item.get("fish_id")
        quantity = item.get("quantity")
        if isinstance(fish_id, bool) or not isinstance(fish_id, int) or fish_id <= 0:
            return jsonify({"error": "fish_id must be a positive integer."}), 400
        if fish_id in seen_fish_ids:
            return jsonify({"error": "Each fish_id may appear only once in an order."}), 400
        if isinstance(quantity, bool) or not isinstance(quantity, (int, float)) or not math.isfinite(quantity) or quantity <= 0:
            return jsonify({"error": "Each quantity must be a positive number."}), 400
        seen_fish_ids.add(fish_id)
        normalized_items.append((fish_id, float(quantity)))

    connection = get_db_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        products = []
        fisherman_id = None
        for fish_id, quantity in normalized_items:
            listing = connection.execute(
                """SELECT fish_id, fisherman_id, fish_name, quantity, price, status
                   FROM fish_listings WHERE fish_id = ?""",
                (fish_id,),
            ).fetchone()
            if listing is None:
                connection.rollback()
                return jsonify({"error": f"Fish listing {fish_id} was not found."}), 404
            if listing["status"] != "available":
                connection.rollback()
                return jsonify({"error": f"Fish listing {fish_id} is not available."}), 409
            if quantity > listing["quantity"] + 1e-9:
                connection.rollback()
                return jsonify({"error": f"Requested quantity exceeds available stock for listing {fish_id}."}), 409
            if fisherman_id is None:
                fisherman_id = listing["fisherman_id"]
            elif fisherman_id != listing["fisherman_id"]:
                connection.rollback()
                return jsonify({"error": "Each order can contain listings from only one fisherman."}), 400
            products.append((listing, quantity))

        total = sum(
            (Decimal(str(listing["price"])) * Decimal(str(quantity)) for listing, quantity in products),
            Decimal("0"),
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cursor = connection.execute(
            "INSERT INTO orders (customer_id, total_amount) VALUES (?, ?)",
            (session["user_id"], float(total)),
        )
        order_id = cursor.lastrowid

        for listing, quantity in products:
            connection.execute(
                "INSERT INTO order_items (order_id, fish_id, quantity, price) VALUES (?, ?, ?, ?)",
                (order_id, listing["fish_id"], quantity, listing["price"]),
            )
            remaining = listing["quantity"] - quantity
            if math.isclose(remaining, 0.0, abs_tol=1e-9):
                connection.execute(
                    "UPDATE fish_listings SET quantity = 0, status = 'sold' WHERE fish_id = ?",
                    (listing["fish_id"],),
                )
            else:
                connection.execute(
                    "UPDATE fish_listings SET quantity = ? WHERE fish_id = ?",
                    (remaining, listing["fish_id"]),
                )

        customer = connection.execute(
            "SELECT name FROM users WHERE user_id = ?", (session["user_id"],)
        ).fetchone()
        item_summary = ", ".join(
            f"{quantity:g} kg of {listing['fish_name']}" for listing, quantity in products
        )
        create_notification(
            connection,
            recipient_id=fisherman_id,
            sender_id=session["user_id"],
            notification_type="order_placed",
            title="New order received",
            description=f"{customer['name']} placed an order for {item_summary}.",
            reference_type="order",
            reference_id=order_id,
        )

        connection.commit()
        order = connection.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        return jsonify({"order": serialize_order(connection, order)}), 201
    except (sqlite3.IntegrityError, InvalidOperation):
        connection.rollback()
        return jsonify({"error": "The order could not be completed. Check the listing and quantity."}), 409
    finally:
        connection.close()


@orders_bp.get("/api/orders")
def list_orders():
    """Return the signed-in customer's orders or a fisherman's incoming orders."""
    user_id = session.get("user_id")
    if user_id is None:
        return jsonify({"error": "Please log in first."}), 401
    connection = get_db_connection()
    try:
        user = connection.execute("SELECT role FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if user is None:
            session.clear()
            return jsonify({"error": "Account not found. Please log in again."}), 401
        if user["role"] == "customer":
            orders = connection.execute(
                "SELECT * FROM orders WHERE customer_id = ? ORDER BY created_at DESC, order_id DESC",
                (user_id,),
            ).fetchall()
        else:
            orders = connection.execute(
                """SELECT DISTINCT o.* FROM orders AS o
                   JOIN order_items AS oi ON oi.order_id = o.order_id
                   JOIN fish_listings AS fl ON fl.fish_id = oi.fish_id
                   WHERE fl.fisherman_id = ?
                   ORDER BY o.created_at DESC, o.order_id DESC""",
                (user_id,),
            ).fetchall()
        return jsonify({"orders": [serialize_order(connection, order) for order in orders], "count": len(orders)})
    finally:
        connection.close()


@orders_bp.get("/api/orders/<int:order_id>")
def get_order(order_id):
    """Return an order to its customer or the fisherman fulfilling it."""
    user_id = session.get("user_id")
    if user_id is None:
        return jsonify({"error": "Please log in first."}), 401
    connection = get_db_connection()
    try:
        user = connection.execute("SELECT role FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if user is None:
            session.clear()
            return jsonify({"error": "Account not found. Please log in again."}), 401
        order = get_accessible_order(connection, order_id, user_id, user["role"])
        if order is None:
            return jsonify({"error": "Order not found."}), 404
        return jsonify({"order": serialize_order(connection, order)})
    finally:
        connection.close()


@orders_bp.put("/api/orders/<int:order_id>/status")
def update_order_status(order_id):
    """Allow the customer or fulfilling fisherman to advance/cancel an order."""
    user_id = session.get("user_id")
    if user_id is None:
        return jsonify({"error": "Please log in first."}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("order_status"), str):
        return jsonify({"error": "Send order_status in a JSON object."}), 400
    new_status = data["order_status"]

    connection = get_db_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = connection.execute("SELECT role FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if user is None:
            session.clear()
            return jsonify({"error": "Account not found. Please log in again."}), 401
        role = user["role"]
        order = get_accessible_order(connection, order_id, user_id, role)
        if order is None:
            return jsonify({"error": "Order not found."}), 404

        current_status = order["order_status"]
        if role == "customer":
            valid_transition = order["customer_id"] == user_id and current_status == "pending" and new_status == "cancelled"
        else:
            transitions = {"pending": {"confirmed", "rejected"}, "confirmed": {"completed"}}
            valid_transition = new_status in transitions.get(current_status, set())
        if not valid_transition:
            return jsonify({"error": "That order status change is not allowed."}), 400

        if new_status in {"cancelled", "rejected"}:
            items = connection.execute(
                "SELECT fish_id, quantity FROM order_items WHERE order_id = ?",
                (order_id,),
            ).fetchall()
            for item in items:
                connection.execute(
                    """UPDATE fish_listings
                       SET quantity = quantity + ?,
                           status = CASE WHEN status = 'sold' THEN 'available' ELSE status END
                       WHERE fish_id = ?""",
                    (item["quantity"], item["fish_id"]),
                )
        connection.execute(
            "UPDATE orders SET order_status = ? WHERE order_id = ?",
            (new_status, order_id),
        )
        if role == "fisherman" and new_status in {"confirmed", "rejected", "completed"}:
            fisherman = connection.execute(
                "SELECT name FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            fish_rows = connection.execute(
                """SELECT fl.fish_name, oi.quantity FROM order_items AS oi
                   JOIN fish_listings AS fl ON fl.fish_id = oi.fish_id
                   WHERE oi.order_id = ?""",
                (order_id,),
            ).fetchall()
            item_summary = ", ".join(
                f"{row['quantity']:g} kg of {row['fish_name']}" for row in fish_rows
            )
            event = {
                "confirmed": ("order_accepted", "Order accepted", f"Your order for {item_summary} was accepted by {fisherman['name']}"),
                "rejected": ("order_rejected", "Order rejected", f"Your order for {item_summary} was rejected by {fisherman['name']}"),
                "completed": ("order_completed", "Order completed", f"Your order for {item_summary} was marked completed by {fisherman['name']}"),
            }[new_status]
            create_notification(
                connection,
                recipient_id=order["customer_id"],
                sender_id=user_id,
                notification_type=event[0],
                title=event[1],
                description=event[2] + ".",
                reference_type="order",
                reference_id=order_id,
            )
        connection.commit()
        updated = connection.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        return jsonify({"order": serialize_order(connection, updated)})
    finally:
        connection.close()

