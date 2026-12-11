import os
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "keepdoing.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
    ).fetchone()
    return row is not None


def _column_names(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {r["name"] for r in rows}


def init_db() -> None:
    now_str = datetime.now().isoformat(timespec="seconds")
    default_target_date = (date.today() + timedelta(days=45)).isoformat()

    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                is_active INTEGER NOT NULL DEFAULT 1,
                nickname TEXT NOT NULL DEFAULT 'KeepDoing 用户',
                avatar TEXT NOT NULL DEFAULT '👤',
                slogan TEXT NOT NULL DEFAULT '每天记录体重，向更健康的自己迈进！',
                height_cm REAL NOT NULL DEFAULT 170.0,
                start_weight REAL NOT NULL DEFAULT 72.0,
                target_weight REAL NOT NULL DEFAULT 65.0,
                target_date TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                last_login_at TEXT DEFAULT ''
            )
            """
        )

        # Handle migration from legacy single-user schema if needed
        legacy_records: list[dict[str, Any]] = []
        legacy_settings: dict[str, Any] = {}
        if _table_exists(conn, "weight_records") and "user_id" not in _column_names(
            conn, "weight_records"
        ):
            legacy_records = [
                dict(r) for r in conn.execute("SELECT * FROM weight_records").fetchall()
            ]
            if _table_exists(conn, "user_settings"):
                srow = conn.execute("SELECT * FROM user_settings WHERE id = 1").fetchone()
                if srow:
                    legacy_settings = dict(srow)
            conn.execute("DROP TABLE weight_records")
            if _table_exists(conn, "user_settings"):
                conn.execute("DROP TABLE user_settings")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS weight_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                record_date TEXT NOT NULL,
                weight REAL NOT NULL,
                body_fat REAL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(user_id, record_date),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        # Seed default admin user if no users exist
        user_count = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        if user_count == 0:
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, password_hash, role, is_active,
                    nickname, avatar, slogan,
                    height_cm, start_weight, target_weight, target_date,
                    created_at, last_login_at
                ) VALUES (?, ?, 'admin', 1, ?, ?, ?, ?, ?, ?, ?, ?, '')
                """,
                (
                    "admin",
                    generate_password_hash("admin123"),
                    legacy_settings.get("nickname", "管理员"),
                    legacy_settings.get("avatar", "🛡️"),
                    legacy_settings.get("slogan", "每天记录体重，向更健康的自己迈进！"),
                    float(legacy_settings.get("height_cm", 170.0)),
                    float(legacy_settings.get("start_weight", 72.0)),
                    float(legacy_settings.get("target_weight", 65.0)),
                    legacy_settings.get("target_date") or default_target_date,
                    now_str,
                ),
            )
            admin_id = cur.lastrowid

            if legacy_records:
                for rec in legacy_records:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO weight_records (
                            user_id, record_date, weight, body_fat, note, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            admin_id,
                            rec["record_date"],
                            rec["weight"],
                            rec["body_fat"],
                            rec.get("note", ""),
                            rec.get("created_at", now_str),
                            rec.get("updated_at", now_str),
                        ),
                    )
            else:
                _seed_demo_records(conn, admin_id)

            # Seed one sample regular user so admin management has multiple users to explore
            demo_cur = conn.execute(
                """
                INSERT INTO users (
                    username, password_hash, role, is_active,
                    nickname, avatar, slogan,
                    height_cm, start_weight, target_weight, target_date,
                    created_at, last_login_at
                ) VALUES (?, ?, 'user', 1, '小宇', '🏃', '自律带来自由，加油！', 165.0, 60.0, 54.0, ?, ?, '')
                """,
                (
                    "demo",
                    generate_password_hash("demo123"),
                    default_target_date,
                    now_str,
                ),
            )
            _seed_short_records(conn, demo_cur.lastrowid, [60.0, 59.8, 59.5, 59.6, 59.2, 58.9, 58.6])

        conn.commit()


def _seed_demo_records(conn: sqlite3.Connection, user_id: int) -> None:
    """Seed 28 consecutive days ending today for a user."""
    today = date.today()
    sample_weights = [
        72.0, 71.9, 71.8, 71.7, 71.8, 71.5, 71.4,
        71.3, 71.1, 71.0, 71.1, 70.9, 70.7, 70.6,
        70.5, 70.3, 70.4, 70.1, 70.0, 69.8, 69.6,
        69.5, 69.2, 69.0, 68.9, 69.0, 68.8, 68.5,
    ]
    sample_notes = {
        0: "开始 KeepDoing 体重管理计划",
        6: "坚持一周，规律作息",
        13: "两周打卡完成，慢跑 5 公里",
        20: "控制晚餐碳水，状态不错",
        25: "昨晚聚餐略有波动",
        26: "晨起空腹测量",
        27: "晨起空腹，继续保持！",
    }
    now_str = datetime.now().isoformat(timespec="seconds")
    total = len(sample_weights)
    for idx, weight in enumerate(sample_weights):
        rec_date = (today - timedelta(days=(total - 1 - idx))).isoformat()
        note = sample_notes.get(idx, "")
        conn.execute(
            """
            INSERT OR REPLACE INTO weight_records (
                user_id, record_date, weight, body_fat, note, created_at, updated_at
            ) VALUES (?, ?, ?, NULL, ?, ?, ?)
            """,
            (user_id, rec_date, weight, note, now_str, now_str),
        )


def _seed_short_records(conn: sqlite3.Connection, user_id: int, weights: list[float]) -> None:
    today = date.today()
    now_str = datetime.now().isoformat(timespec="seconds")
    total = len(weights)
    for idx, weight in enumerate(weights):
        rec_date = (today - timedelta(days=(total - 1 - idx))).isoformat()
        note = "晨起记录" if idx == total - 1 else ""
        conn.execute(
            """
            INSERT OR REPLACE INTO weight_records (
                user_id, record_date, weight, body_fat, note, created_at, updated_at
            ) VALUES (?, ?, ?, NULL, ?, ?, ?)
            """,
            (user_id, rec_date, weight, note, now_str, now_str),
        )


# -------------------------
# User & Auth Helpers
# -------------------------


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def get_user_by_username(username: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)
        ).fetchone()
        return dict(row) if row else None


def authenticate_user(username: str, password: str) -> tuple[dict[str, Any] | None, str | None]:
    user = get_user_by_username(username)
    if not user or not check_password_hash(user["password_hash"], password):
        return None, "用户名或密码错误"
    if not user["is_active"]:
        return None, "该账号已被管理员禁用，请联系管理员"

    now_str = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?", (now_str, user["id"])
        )
        conn.commit()
    user["last_login_at"] = now_str
    return user, None


def create_user(
    username: str,
    password: str,
    nickname: str = "",
    role: str = "user",
    height_cm: float = 170.0,
    start_weight: float = 70.0,
    target_weight: float = 65.0,
) -> dict[str, Any]:
    username = username.strip()
    nickname = (nickname or "").strip() or username
    role = "admin" if role == "admin" else "user"
    now_str = datetime.now().isoformat(timespec="seconds")
    default_target_date = (date.today() + timedelta(days=45)).isoformat()
    avatar = "🛡️" if role == "admin" else "👤"

    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO users (
                username, password_hash, role, is_active,
                nickname, avatar, slogan,
                height_cm, start_weight, target_weight, target_date,
                created_at, last_login_at
            ) VALUES (?, ?, ?, 1, ?, ?, '每天记录体重，向更健康的自己迈进！', ?, ?, ?, ?, ?, '')
            """,
            (
                username,
                generate_password_hash(password),
                role,
                nickname[:30],
                avatar,
                round(float(height_cm), 1),
                round(float(start_weight), 1),
                round(float(target_weight), 1),
                default_target_date,
                now_str,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def update_user_profile(user_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {
        "nickname",
        "avatar",
        "slogan",
        "height_cm",
        "start_weight",
        "target_weight",
        "target_date",
    }
    fields = {k: v for k, v in data.items() if k in allowed}
    if not fields:
        return get_user_by_id(user_id)

    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [user_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE users SET {set_clause} WHERE id = ?", values)
        conn.commit()
    return get_user_by_id(user_id)


def update_user_password(user_id: int, new_password: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new_password), user_id),
        )
        conn.commit()


# -------------------------
# Admin User Management
# -------------------------


def list_all_users_with_stats(
    query: str = "", role_filter: str = "", status_filter: str = ""
) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                u.*,
                COUNT(w.id) AS record_count,
                (
                    SELECT w2.weight FROM weight_records w2
                    WHERE w2.user_id = u.id
                    ORDER BY w2.record_date DESC
                    LIMIT 1
                ) AS latest_weight,
                (
                    SELECT w2.record_date FROM weight_records w2
                    WHERE w2.user_id = u.id
                    ORDER BY w2.record_date DESC
                    LIMIT 1
                ) AS latest_record_date
            FROM users u
            LEFT JOIN weight_records w ON w.user_id = u.id
            GROUP BY u.id
            ORDER BY u.role ASC, u.id ASC
            """
        ).fetchall()

    users = [dict(r) for r in rows]
    q = (query or "").strip().lower()
    if q:
        users = [
            u
            for u in users
            if q in u["username"].lower() or q in (u["nickname"] or "").lower()
        ]
    if role_filter in ("admin", "user"):
        users = [u for u in users if u["role"] == role_filter]
    if status_filter == "active":
        users = [u for u in users if u["is_active"] == 1]
    elif status_filter == "disabled":
        users = [u for u in users if u["is_active"] == 0]
    return users


def get_admin_overview_stats() -> dict[str, int]:
    with get_connection() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        admin_count = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin'"
        ).fetchone()[0]
        active_count = conn.execute(
            "SELECT COUNT(*) FROM users WHERE is_active = 1"
        ).fetchone()[0]
        disabled_count = total_users - active_count
        total_records = conn.execute("SELECT COUNT(*) FROM weight_records").fetchone()[0]
    return {
        "total_users": total_users,
        "admin_count": admin_count,
        "active_count": active_count,
        "disabled_count": disabled_count,
        "total_records": total_records,
    }


def count_active_admins() -> int:
    with get_connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1"
        ).fetchone()[0]


def admin_update_user(
    target_user_id: int,
    nickname: str | None = None,
    role: str | None = None,
    is_active: int | None = None,
    new_password: str | None = None,
) -> dict[str, Any] | None:
    fields: dict[str, Any] = {}
    if nickname is not None and nickname.strip():
        fields["nickname"] = nickname.strip()[:30]
    if role in ("admin", "user"):
        fields["role"] = role
    if is_active in (0, 1):
        fields["is_active"] = is_active
    if new_password:
        fields["password_hash"] = generate_password_hash(new_password)

    if not fields:
        return get_user_by_id(target_user_id)

    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [target_user_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE users SET {set_clause} WHERE id = ?", values)
        conn.commit()
    return get_user_by_id(target_user_id)


def admin_delete_user(target_user_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM users WHERE id = ?", (target_user_id,))
        conn.commit()
        return cur.rowcount > 0


# -------------------------
# Weight Records (Per-User)
# -------------------------


def reset_demo_data(user_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM weight_records WHERE user_id = ?", (user_id,))
        default_target_date = (date.today() + timedelta(days=45)).isoformat()
        conn.execute(
            """
            UPDATE users
            SET height_cm = 170.0,
                start_weight = 72.0,
                target_weight = 65.0,
                target_date = ?
            WHERE id = ?
            """,
            (default_target_date, user_id),
        )
        _seed_demo_records(conn, user_id)
        conn.commit()


def clear_all_records(user_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM weight_records WHERE user_id = ?", (user_id,))
        conn.commit()


def upsert_record(
    user_id: int,
    record_date: str,
    weight: float,
    body_fat: float | None = None,
    note: str = "",
) -> dict[str, Any]:
    now_str = datetime.now().isoformat(timespec="seconds")
    weight = round(float(weight), 2)
    if body_fat is not None:
        body_fat = round(float(body_fat), 1)
    note = (note or "").strip()

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM weight_records WHERE user_id = ? AND record_date = ?",
            (user_id, record_date),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE weight_records
                SET weight = ?, body_fat = ?, note = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (weight, body_fat, note, now_str, existing["id"], user_id),
            )
            rec_id = existing["id"]
        else:
            cur = conn.execute(
                """
                INSERT INTO weight_records (
                    user_id, record_date, weight, body_fat, note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, record_date, weight, body_fat, note, now_str, now_str),
            )
            rec_id = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM weight_records WHERE id = ?", (rec_id,)).fetchone()
        return dict(row)


def update_record_by_id(
    user_id: int,
    record_id: int,
    record_date: str,
    weight: float,
    body_fat: float | None = None,
    note: str = "",
) -> dict[str, Any] | None:
    now_str = datetime.now().isoformat(timespec="seconds")
    weight = round(float(weight), 2)
    if body_fat is not None:
        body_fat = round(float(body_fat), 1)
    note = (note or "").strip()

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM weight_records WHERE id = ? AND user_id = ?",
            (record_id, user_id),
        ).fetchone()
        if not existing:
            return None
        conn.execute(
            """
            UPDATE weight_records
            SET record_date = ?, weight = ?, body_fat = ?, note = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (record_date, weight, body_fat, note, now_str, record_id, user_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM weight_records WHERE id = ?", (record_id,)).fetchone()
        return dict(row)


def delete_record(user_id: int, record_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM weight_records WHERE id = ? AND user_id = ?",
            (record_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


def get_all_records(user_id: int, order: str = "DESC") -> list[dict[str, Any]]:
    direction = "ASC" if order.upper() == "ASC" else "DESC"
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM weight_records WHERE user_id = ? ORDER BY record_date {direction}",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_records_with_changes(user_id: int, height_cm: float = 170.0) -> list[dict[str, Any]]:
    asc_records = get_all_records(user_id, "ASC")
    enriched: list[dict[str, Any]] = []
    prev_weight: float | None = None
    height_m = height_cm / 100.0 if height_cm > 0 else 1.7

    for rec in asc_records:
        delta = round(rec["weight"] - prev_weight, 2) if prev_weight is not None else None
        bmi = round(rec["weight"] / (height_m * height_m), 1)
        dt = date.fromisoformat(rec["record_date"])
        item = dict(rec)
        item["delta"] = delta
        item["bmi"] = bmi
        item["display_date"] = f"{dt.month}月{dt.day:02d}日"
        item["short_date"] = f"{dt.month:02d}/{dt.day:02d}"
        enriched.append(item)
        prev_weight = rec["weight"]

    enriched.reverse()
    return enriched


def calculate_streak(records_desc: list[dict[str, Any]]) -> int:
    if not records_desc:
        return 0
    date_set = {date.fromisoformat(r["record_date"]) for r in records_desc}
    latest_date = max(date_set)
    today = date.today()
    if (today - latest_date).days > 1:
        return 0
    streak = 0
    cursor = latest_date
    while cursor in date_set:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def classify_bmi(bmi: float) -> dict[str, Any]:
    if bmi < 18.5:
        return {
            "label": "偏瘦",
            "note": "当前 BMI 偏低，建议适当增加营养与力量训练",
            "color": "#3478f6",
            "bg": "#eaf1ff",
            "ring_pct": max(15, min(100, int((bmi / 18.5) * 40))),
        }
    if bmi < 24.0:
        return {
            "label": "正常",
            "note": "✓ 你的 BMI 处于正常范围",
            "color": "#20b879",
            "bg": "#e9f8f1",
            "ring_pct": max(45, min(88, int(40 + ((bmi - 18.5) / 5.5) * 45))),
        }
    if bmi < 28.0:
        return {
            "label": "超重",
            "note": "BMI 略高于正常范围，坚持饮食控制与有氧运动",
            "color": "#f59e0b",
            "bg": "#fef6e7",
            "ring_pct": max(75, min(95, int(75 + ((bmi - 24.0) / 4.0) * 18))),
        }
    return {
        "label": "肥胖",
        "note": "BMI 偏高，建议循序渐进制定减重计划",
        "color": "#ef6287",
        "bg": "#fdecef",
        "ring_pct": 96,
    }


def get_trend_data(user_id: int, range_key: str = "week") -> dict[str, Any]:
    days_map = {
        "week": 7,
        "month": 30,
        "quarter": 90,
        "year": 365,
    }
    days = days_map.get(range_key, 7)
    cutoff = (date.today() - timedelta(days=days - 1)).isoformat()

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT record_date, weight, body_fat, note
            FROM weight_records
            WHERE user_id = ? AND record_date >= ?
            ORDER BY record_date ASC
            """,
            (user_id, cutoff),
        ).fetchall()

    if not rows:
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT record_date, weight, body_fat, note
                FROM weight_records
                WHERE user_id = ?
                ORDER BY record_date DESC
                LIMIT ?
                """,
                (user_id, days),
            ).fetchall()
            rows = list(reversed(rows))

    points = []
    for r in rows:
        dt = date.fromisoformat(r["record_date"])
        points.append(
            {
                "date": r["record_date"],
                "label": f"{dt.month:02d}/{dt.day:02d}",
                "display_date": f"{dt.year}年{dt.month}月{dt.day}日",
                "weight": r["weight"],
                "body_fat": r["body_fat"],
                "note": r["note"],
            }
        )

    user = get_user_by_id(user_id) or {}
    return {
        "range": range_key,
        "target_weight": user.get("target_weight", 65.0),
        "points": points,
    }


def get_dashboard_summary(user_id: int) -> dict[str, Any]:
    user = get_user_by_id(user_id) or {}
    height_cm = float(user.get("height_cm", 170.0))
    target_weight = float(user.get("target_weight", 65.0))
    start_weight = float(user.get("start_weight", 72.0))

    records = get_records_with_changes(user_id, height_cm)
    streak = calculate_streak(records)

    if records:
        latest = records[0]
        current_weight = latest["weight"]
        last_delta = latest["delta"]
        bmi_val = latest["bmi"]
    else:
        current_weight = start_weight
        last_delta = None
        height_m = height_cm / 100.0 if height_cm > 0 else 1.7
        bmi_val = round(current_weight / (height_m * height_m), 1)

    bmi_info = classify_bmi(bmi_val)

    total_goal_diff = start_weight - target_weight
    remaining_signed = round(current_weight - target_weight, 1)
    remaining_abs = round(abs(remaining_signed), 1)

    if abs(total_goal_diff) < 0.01:
        progress_pct = 100 if abs(current_weight - target_weight) < 0.1 else 0
        achieved_diff = 0.0
        goal_mode = "maintain"
    elif total_goal_diff > 0:
        goal_mode = "lose"
        achieved_diff = round(start_weight - current_weight, 1)
        progress_pct = int(round(max(0.0, min(100.0, (achieved_diff / total_goal_diff) * 100))))
    else:
        goal_mode = "gain"
        achieved_diff = round(current_weight - start_weight, 1)
        progress_pct = int(round(max(0.0, min(100.0, (achieved_diff / abs(total_goal_diff)) * 100))))

    weights = [r["weight"] for r in records]
    stats_extra = {
        "count": len(records),
        "max_weight": max(weights) if weights else None,
        "min_weight": min(weights) if weights else None,
        "avg_weight": round(sum(weights) / len(weights), 1) if weights else None,
        "total_change": round(records[0]["weight"] - records[-1]["weight"], 1)
        if len(records) >= 2
        else 0.0,
    }

    return {
        "settings": user,
        "current_weight": current_weight,
        "last_delta": last_delta,
        "target_weight": target_weight,
        "start_weight": start_weight,
        "remaining_abs": remaining_abs,
        "remaining_signed": remaining_signed,
        "goal_mode": goal_mode,
        "achieved_diff": achieved_diff,
        "progress_pct": progress_pct,
        "streak": streak,
        "bmi": bmi_val,
        "bmi_info": bmi_info,
        "recent_records": records[:5],
        "all_records": records,
        "stats_extra": stats_extra,
    }
