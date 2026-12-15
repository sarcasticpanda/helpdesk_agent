from datetime import datetime
from statistics import median


def summarize(db, start: str | None, end: str | None) -> dict:
    args = (start, start, end, end)
    date_filter = "(? IS NULL OR substr(t.created_at, 1, 10) >= ?) AND (? IS NULL OR substr(t.created_at, 1, 10) <= ?)"
    tickets = list(db.execute(f"SELECT * FROM tickets t WHERE {date_filter}", args))
    cross = db.execute(
        f"SELECT language, category, count(*) AS total FROM tickets t WHERE {date_filter} "
        "GROUP BY language, category ORDER BY total DESC, language, category",
        args,
    ).fetchall()
    reviewed = db.execute(
        f"SELECT count(*) AS count, sum(r.expected_queue = t.initial_queue) AS correct FROM tickets t "
        "JOIN routing_reviews r ON r.id = (SELECT max(rr.id) FROM routing_reviews rr WHERE rr.ticket_id = t.id) "
        f"WHERE {date_filter}", args,
    ).fetchone()
    seconds = [
        (datetime.fromisoformat(t["first_reply_at"]) - datetime.fromisoformat(t["created_at"])).total_seconds()
        for t in tickets if t["first_reply_at"]
    ]
    return {
        "total": len(tickets), "cross": cross, "reviewed": reviewed["count"], "correct": reviewed["correct"] or 0,
        "replied": len(seconds), "median_minutes": round(median(seconds) / 60, 1) if seconds else None,
    }
