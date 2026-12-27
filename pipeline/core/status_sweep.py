"""
status_sweep.py — Runs after every pipeline upsert.
Recalculates status for every active hackathon based on today's date.
Also checks URL health and increments url_health_fails.
"""
from datetime import date, datetime, timezone
import httpx
from psycopg2.extras import DictCursor

from pipeline.db.client import get_connection

def _today() -> date:
    return datetime.now(timezone.utc).date()

def calculate_status(reg_close_str: str, reg_open_str: str = None) -> str:
    today = _today()
    try:
        reg_close = date.fromisoformat(str(reg_close_str)[:10])
    except (ValueError, TypeError):
        return "OPEN"

    if today > reg_close:
        return "CLOSED"

    # Registration that has not opened yet is UPCOMING even when the window is short.
    # Checking the closing window first labelled a not-yet-open hackathon CLOSING_SOON.
    if reg_open_str:
        try:
            reg_open = date.fromisoformat(str(reg_open_str)[:10])
            if today < reg_open:
                return "UPCOMING"
        except (ValueError, TypeError):
            pass

    if (reg_close - today).days <= 7:
        return "CLOSING_SOON"

    return "OPEN"

URL_FAIL_LIMIT = 7


def _pending_update(updates: list, row_id) -> dict | None:
    """Return the queued update for this row, or None."""
    for update in updates:
        if update["id"] == row_id:
            return update
    return None


def _check_url_health(url: str) -> bool:
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            r = client.head(url, headers={"User-Agent": "1ph-bot/1.0"})
            if r.status_code < 400:
                return True
            r2 = client.get(url, headers={"User-Agent": "1ph-bot/1.0"})
            return r2.status_code < 400
    except Exception:
        return False

def run_sweep(client) -> dict:
    summary = {"updated": 0, "closed": 0, "url_flagged": 0, "errors": 0, "deleted": 0}

    try:
        with get_connection() as conn:
            with conn.cursor(cursor_factory=DictCursor) as cur:
                cur.execute('SELECT id, "registrationClose", "registrationOpen", status, "applyUrl", "urlHealthFails" FROM "Hackathon"')
                rows = [dict(r) for r in cur.fetchall()]
    except Exception as e:
        print(f"[status_sweep] Failed to fetch rows: {e}")
        summary["errors"] += 1
        return summary

    updates = []

    for row in rows:
        try:
            new_status = calculate_status(
                row.get("registrationClose", ""),
                row.get("registrationOpen"),
            )

            if new_status != row.get("status"):
                update = {"id": row["id"], "status": new_status}
                if new_status == "CLOSED":
                    summary["closed"] += 1
                updates.append(update)

            current_fails = row.get("urlHealthFails") or 0
            url = row.get("applyUrl", "")
            
            effective_status = new_status if any(u.get("id") == row["id"] for u in updates) else row.get("status")

            if url and effective_status != "CLOSED":
                alive = _check_url_health(url)
                if not alive:
                    new_fails = current_fails + 1
                    pending = _pending_update(updates, row["id"])
                    if pending is None:
                        pending = {"id": row["id"]}
                        updates.append(pending)
                    pending["urlHealthFails"] = new_fails
                    # The fail threshold closes the row on its own. It used to
                    # apply only when the same row had already queued an update,
                    # so a row whose dates were current took one sweep too many.
                    if new_fails >= URL_FAIL_LIMIT and pending.get("status") != "CLOSED":
                        pending["status"] = "CLOSED"
                        summary["closed"] += 1
                    summary["url_flagged"] += 1
                elif current_fails > 0:
                    pending = _pending_update(updates, row["id"])
                    if pending is None:
                        pending = {"id": row["id"]}
                        updates.append(pending)
                    pending["urlHealthFails"] = 0
        except Exception as e:
            print(f"[status_sweep] Error processing row {row.get('id')}: {e}")
            summary["errors"] += 1

    chunk_size = 50
    for i in range(0, len(updates), chunk_size):
        chunk = updates[i : i + chunk_size]
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    for record in chunk:
                        rid = record.pop("id")
                        keys = list(record.keys())
                        values = list(record.values())
                        set_clause = ", ".join([f'"{k}" = %s' for k in keys])
                        query = f'UPDATE "Hackathon" SET {set_clause} WHERE id = %s'
                        params = values + [rid]
                        cur.execute(query, params)
                        record["id"] = rid
                conn.commit()
            summary["updated"] += len(chunk)
        except Exception as e:
            print(f"[status_sweep] Batch update error: {e}")
            summary["errors"] += 1

    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute('DELETE FROM "Hackathon" WHERE status = %s AND "registrationClose" < %s', ('CLOSED', cutoff))
                deleted_count = cur.rowcount
            conn.commit()
        summary["deleted"] = deleted_count
        print(f"[status_sweep] Deleted {deleted_count} CLOSED hackathons with deadline before {cutoff[:10]}")
    except Exception as e:
        print(f"[status_sweep] Deletion error: {e}")
        summary["errors"] += 1

    return summary
