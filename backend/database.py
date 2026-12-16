"""SQLite connection and schema setup for the fish marketplace."""

import sqlite3
from pathlib import Path


DATABASE_PATH = Path(__file__).resolve().parent / "marketplace.db"


def get_db_connection():
    """Open a database connection with foreign-key checks enabled."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def migrate_fish_quantity_constraint(connection):
    """Allow zero remaining stock while preserving existing fish and order records."""
    table = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'fish_listings'"
    ).fetchone()
    normalized_sql = " ".join(table["sql"].lower().split()) if table else ""
    normalized_sql = normalized_sql.replace("check(", "check (")
    if table is None or "check (quantity > 0)" not in normalized_sql:
        return

    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        connection.executescript(
            """
            BEGIN IMMEDIATE;
            CREATE TABLE fish_listings_new (
                fish_id INTEGER PRIMARY KEY AUTOINCREMENT,
                fisherman_id INTEGER NOT NULL,
                fish_name TEXT NOT NULL,
                description TEXT,
                quantity REAL NOT NULL CHECK (quantity >= 0),
                price REAL NOT NULL CHECK (price >= 0),
                image_path TEXT,
                voice_only INTEGER NOT NULL DEFAULT 0 CHECK (voice_only IN (0, 1)),
                voice_audio_path TEXT,
                catch_period TEXT CHECK (catch_period IS NULL OR catch_period IN ('morning', 'afternoon', 'evening')),
                pickup_location TEXT,
                catch_date TEXT,
                availability_date TEXT,
                availability_time TEXT,
                status TEXT NOT NULL DEFAULT 'available'
                    CHECK (status IN ('available', 'reserved', 'sold', 'unavailable')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (fisherman_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
            INSERT INTO fish_listings_new
                (fish_id, fisherman_id, fish_name, description, quantity, price,
                 image_path, voice_only, voice_audio_path, catch_period, pickup_location, catch_date, availability_date, availability_time, status, created_at)
            SELECT fish_id, fisherman_id, fish_name, description, quantity, price,
                   image_path, voice_only, voice_audio_path, catch_period, pickup_location, catch_date, availability_date, availability_time, status, created_at
            FROM fish_listings;
            DROP TABLE fish_listings;
            ALTER TABLE fish_listings_new RENAME TO fish_listings;
            COMMIT;
            """
        )
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.execute("PRAGMA foreign_keys = ON")

    violations = connection.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise sqlite3.IntegrityError("Database migration found broken foreign-key references.")

    connection.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_fish_listings_fisherman
            ON fish_listings(fisherman_id);
        CREATE INDEX IF NOT EXISTS idx_fish_listings_status
            ON fish_listings(status);
        """
    )


def migrate_order_status_constraint(connection):
    """Add rejected orders while preserving existing orders and item references."""
    table = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'orders'"
    ).fetchone()
    normalized_sql = " ".join(table["sql"].lower().split()) if table else ""
    if table is None or "'rejected'" in normalized_sql:
        return

    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        connection.executescript(
            """
            BEGIN IMMEDIATE;
            CREATE TABLE orders_new (
                order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                total_amount REAL NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
                order_status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (order_status IN ('pending', 'confirmed', 'completed', 'cancelled', 'rejected')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES users(user_id) ON DELETE RESTRICT
            );
            INSERT INTO orders_new (order_id, customer_id, total_amount, order_status, created_at)
                SELECT order_id, customer_id, total_amount, order_status, created_at FROM orders;
            DROP TABLE orders;
            ALTER TABLE orders_new RENAME TO orders;
            COMMIT;
            """
        )
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.execute("PRAGMA foreign_keys = ON")

    violations = connection.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise sqlite3.IntegrityError("Order migration found broken foreign-key references.")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id)"
    )


def initialize_db():
    """Create project tables and apply safe schema updates when needed."""
    schema = """
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL COLLATE NOCASE UNIQUE,
        phone TEXT,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('fisherman', 'customer')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS fish_listings (
        fish_id INTEGER PRIMARY KEY AUTOINCREMENT,
        fisherman_id INTEGER NOT NULL,
        fish_name TEXT NOT NULL,
        description TEXT,
        quantity REAL NOT NULL CHECK (quantity >= 0),
        price REAL NOT NULL CHECK (price >= 0),
        image_path TEXT,
        voice_only INTEGER NOT NULL DEFAULT 0 CHECK (voice_only IN (0, 1)),
        voice_audio_path TEXT,
        catch_period TEXT CHECK (catch_period IS NULL OR catch_period IN ('morning', 'afternoon', 'evening')),
        pickup_location TEXT,
        catch_date TEXT,
        availability_date TEXT,
        availability_time TEXT,
        status TEXT NOT NULL DEFAULT 'available'
            CHECK (status IN ('available', 'reserved', 'sold', 'unavailable')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (fisherman_id) REFERENCES users(user_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        total_amount REAL NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
        order_status TEXT NOT NULL DEFAULT 'pending'
            CHECK (order_status IN ('pending', 'confirmed', 'completed', 'cancelled', 'rejected')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (customer_id) REFERENCES users(user_id) ON DELETE RESTRICT
    );

    CREATE TABLE IF NOT EXISTS order_items (
        order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        fish_id INTEGER NOT NULL,
        quantity REAL NOT NULL CHECK (quantity > 0),
        price REAL NOT NULL CHECK (price >= 0),
        FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
        FOREIGN KEY (fish_id) REFERENCES fish_listings(fish_id) ON DELETE RESTRICT
    );

    CREATE TABLE IF NOT EXISTS messages (
        message_id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_id INTEGER NOT NULL,
        receiver_id INTEGER NOT NULL,
        message_type TEXT NOT NULL CHECK (message_type IN ('text', 'audio', 'voice')),
        message_text TEXT,
        audio_path TEXT,
        order_id INTEGER,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (sender_id) REFERENCES users(user_id) ON DELETE CASCADE,
        FOREIGN KEY (receiver_id) REFERENCES users(user_id) ON DELETE CASCADE,
        FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS message_translations (
        message_id INTEGER PRIMARY KEY,
        source_language TEXT NOT NULL CHECK (source_language IN ('kn', 'en')),
        target_language TEXT NOT NULL CHECK (target_language IN ('kn', 'en')),
        translated_text TEXT NOT NULL,
        translated_audio_path TEXT,
        FOREIGN KEY (message_id) REFERENCES messages(message_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS notifications (
        notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
        recipient_id INTEGER NOT NULL,
        sender_id INTEGER,
        notification_type TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        reference_type TEXT NOT NULL CHECK (reference_type IN ('message', 'order')),
        reference_id INTEGER NOT NULL,
        is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (recipient_id) REFERENCES users(user_id) ON DELETE CASCADE,
        FOREIGN KEY (sender_id) REFERENCES users(user_id) ON DELETE SET NULL,
        UNIQUE (recipient_id, notification_type, reference_type, reference_id)
    );

    CREATE INDEX IF NOT EXISTS idx_fish_listings_fisherman
        ON fish_listings(fisherman_id);
    CREATE INDEX IF NOT EXISTS idx_fish_listings_status
        ON fish_listings(status);
    CREATE INDEX IF NOT EXISTS idx_orders_customer
        ON orders(customer_id);
    CREATE INDEX IF NOT EXISTS idx_messages_conversation
        ON messages(sender_id, receiver_id, created_at);
    CREATE INDEX IF NOT EXISTS idx_notifications_recipient
        ON notifications(recipient_id, is_read, created_at DESC);
    """

    connection = get_db_connection()
    try:
        connection.executescript(schema)
        fish_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(fish_listings)").fetchall()
        }
        missing_fish_columns = {
            "catch_period": "TEXT CHECK (catch_period IS NULL OR catch_period IN ('morning', 'afternoon', 'evening'))",
            "pickup_location": "TEXT",
            "voice_only": "INTEGER NOT NULL DEFAULT 0 CHECK (voice_only IN (0, 1))",
            "voice_audio_path": "TEXT",
        }
        for column, definition in missing_fish_columns.items():
            if column not in fish_columns:
                connection.execute(f"ALTER TABLE fish_listings ADD COLUMN {column} {definition}")
        message_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(messages)").fetchall()
        }
        if "order_id" not in message_columns:
            connection.execute(
                "ALTER TABLE messages ADD COLUMN order_id INTEGER REFERENCES orders(order_id) ON DELETE SET NULL"
            )
        migrate_fish_quantity_constraint(connection)
        migrate_order_status_constraint(connection)
        connection.commit()
    finally:
        connection.close()

