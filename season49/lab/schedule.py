"""One local calendar. Rows are (event_id, YYYY-MM-DD, HH:MM)."""


def query(rows):
    """Return a new list, earliest first. Preserve ties and leave rows intact."""
    return sorted(rows, key=lambda row: row[2])
