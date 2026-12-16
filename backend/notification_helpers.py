"""Helpers for adding durable notifications inside an existing transaction."""


def create_notification(
    connection,
    *,
    recipient_id,
    sender_id,
    notification_type,
    title,
    description,
    reference_type,
    reference_id,
):
    """Insert a notification once, using the caller's transaction."""
    connection.execute(
        """INSERT OR IGNORE INTO notifications
           (recipient_id, sender_id, notification_type, title, description,
            reference_type, reference_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            recipient_id,
            sender_id,
            notification_type,
            title,
            description,
            reference_type,
            reference_id,
        ),
    )
