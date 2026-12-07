"""Registration, login, and profile endpoints."""

import re
import sqlite3
from functools import wraps

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db_connection


users_bp = Blueprint("users", __name__)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PUBLIC_USER_FIELDS = "user_id, name, email, phone, role, created_at"


def login_required(view_function):
    """Require a logged-in session before calling a profile endpoint."""
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Please log in first."}), 401
        return view_function(*args, **kwargs)

    return wrapped_view


def read_json_object():
    """Read JSON input and ensure the request body is an object."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


@users_bp.post("/api/register")
def register():
    """Create an account and return its public profile fields."""
    data = read_json_object()
    if data is None:
        return jsonify({"error": "Send the account details as a JSON object."}), 400

    name = data.get("name")
    email = data.get("email")
    phone = data.get("phone", "")
    password = data.get("password")
    role = data.get("role")

    if not all(isinstance(value, str) for value in (name, email, phone, password, role)):
        return jsonify({"error": "name, email, password, and role are required; phone must be text."}), 400

    name = name.strip()
    email = email.strip().lower()
    phone = phone.strip()
    role = role.strip().lower()

    if not name or len(name) > 100:
        return jsonify({"error": "Name must be between 1 and 100 characters."}), 400
    if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
        return jsonify({"error": "Enter a valid email address."}), 400
    if len(phone) > 30:
        return jsonify({"error": "Phone must be 30 characters or fewer."}), 400
    if len(password) < 8 or len(password) > 128:
        return jsonify({"error": "Password must be between 8 and 128 characters."}), 400
    if role not in ("customer", "fisherman"):
        return jsonify({"error": "Role must be 'customer' or 'fisherman'."}), 400

    connection = get_db_connection()
    try:
        cursor = connection.execute(
            """INSERT INTO users (name, email, phone, password_hash, role)
               VALUES (?, ?, ?, ?, ?)""",
            (name, email, phone or None, generate_password_hash(password), role),
        )
        connection.commit()
        user = connection.execute(
            f"SELECT {PUBLIC_USER_FIELDS} FROM users WHERE user_id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return jsonify({"user": dict(user)}), 201
    except sqlite3.IntegrityError:
        connection.rollback()
        return jsonify({"error": "An account with that email already exists."}), 409
    finally:
        connection.close()


@users_bp.post("/api/login")
def login():
    """Check credentials and start a browser session."""
    data = read_json_object()
    if data is None:
        return jsonify({"error": "Send email and password as a JSON object."}), 400

    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Email and password are required."}), 400

    connection = get_db_connection()
    try:
        user = connection.execute(
            "SELECT user_id, password_hash FROM users WHERE email = ? COLLATE NOCASE",
            (email.strip(),),
        ).fetchone()
    finally:
        connection.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Email or password is incorrect."}), 401

    session.clear()
    session["user_id"] = user["user_id"]
    return jsonify({"message": "Login successful."})


@users_bp.get("/api/users/profile")
@login_required
def profile():
    """Return the current account's public profile."""
    connection = get_db_connection()
    try:
        user = connection.execute(
            f"SELECT {PUBLIC_USER_FIELDS} FROM users WHERE user_id = ?",
            (session["user_id"],),
        ).fetchone()
    finally:
        connection.close()

    if user is None:
        session.clear()
        return jsonify({"error": "Account not found. Please log in again."}), 401
    return jsonify({"user": dict(user)})
