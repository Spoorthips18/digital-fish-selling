"""Authenticated, recipient-scoped notification APIs."""

from functools import wraps

from flask import Blueprint, jsonify, request, session

from database import get_db_connection


notifications_bp = Blueprint("notifications", __name__)


def login_required(view_function):
    @wraps(view_function)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            return jsonify({"error": "Please log in first."}), 401
        connection = get_db_connection()
        try:
            user = connection.execute(
                "SELECT user_id FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        finally:
            connection.close()
        if user is None:
            session.clear()
            return jsonify({"error": "Account not found. Please log in again."}), 401
        return view_function(*args, **kwargs)

    return wrapped


@notifications_bp.get("/api/notifications")
@login_required
def list_notifications():
    try:
        limit = min(max(int(request.args.get("limit", "30")), 1), 100)
    except ValueError:
        return jsonify({"error": "limit must be a number from 1 to 100."}), 400

    connection = get_db_connection()
    try:
        rows = connection.execute(
            """SELECT n.notification_id, n.sender_id, u.name AS sender_name,
                      n.notification_type, n.title, n.description, n.reference_type,
                      n.reference_id, n.is_read, n.created_at, m.order_id AS related_order_id
               FROM notifications AS n
               LEFT JOIN users AS u ON u.user_id = n.sender_id
               LEFT JOIN messages AS m
                 ON n.reference_type = 'message' AND m.message_id = n.reference_id
               WHERE n.recipient_id = ?
               ORDER BY n.created_at DESC, n.notification_id DESC
               LIMIT ?""",
            (session["user_id"], limit),
        ).fetchall()
        unread = connection.execute(
            "SELECT COUNT(*) FROM notifications WHERE recipient_id = ? AND is_read = 0",
            (session["user_id"],),
        ).fetchone()[0]
        return jsonify({"notifications": [dict(row) for row in rows], "unread_count": unread})
    finally:
        connection.close()


@notifications_bp.get("/api/notifications/unread-count")
@login_required
def unread_count():
    connection = get_db_connection()
    try:
        count = connection.execute(
            "SELECT COUNT(*) FROM notifications WHERE recipient_id = ? AND is_read = 0",
            (session["user_id"],),
        ).fetchone()[0]
        return jsonify({"unread_count": count})
    finally:
        connection.close()


@notifications_bp.patch("/api/notifications/<int:notification_id>/read")
@login_required
def mark_notification_read(notification_id):
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            "UPDATE notifications SET is_read = 1 WHERE notification_id = ? AND recipient_id = ?",
            (notification_id, session["user_id"]),
        )
        connection.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Notification not found."}), 404
        return jsonify({"status": "read", "notification_id": notification_id})
    finally:
        connection.close()


@notifications_bp.patch("/api/notifications/read-all")
@login_required
def mark_all_notifications_read():
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            "UPDATE notifications SET is_read = 1 WHERE recipient_id = ? AND is_read = 0",
            (session["user_id"],),
        )
        connection.commit()
        return jsonify({"status": "read", "updated": cursor.rowcount})
    finally:
        connection.close()
