#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import hashlib
import json
from datetime import datetime, timedelta
from typing import Iterable

from project.db.database import get_conn


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ensure_default_admin() -> None:
    create_user("123456", "123456", "admin")


def create_user(username: str, password: str, role: str = "operator") -> bool:
    with get_conn() as conn:
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO users(username, password, role) VALUES (?, ?, ?)",
                (username, sha256_text(password), role),
            )
            return True
        except Exception:
            return False


def verify_user(username: str, password: str):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, username, role FROM users WHERE username = ? AND password = ?",
            (username, sha256_text(password)),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def save_detection_record(user_id: int, image_path: str, result: Iterable[dict], summary: str, result_image_path: str = "") -> int:
    result_json = json.dumps(list(result), ensure_ascii=False)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO detection_records(user_id, image_path, result_json, defect_summary, result_image_path)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, image_path, result_json, summary, result_image_path),
        )
        return cur.lastrowid


def list_records(
    limit: int = 500,
    defect_keyword: str = "",
    start_date: str = "",
    end_date: str = "",
    viewer_user_id: int = 0,
    viewer_role: str = "operator",
):
    sql = """
        SELECT dr.id, dr.user_id, dr.created_at, dr.image_path, dr.defect_summary, dr.result_json, dr.result_image_path,
               u.username
        FROM detection_records dr
        LEFT JOIN users u ON u.id = dr.user_id
    """
    params = []
    where_parts = []
    if defect_keyword:
        where_parts.append("dr.defect_summary LIKE ?")
        params.append(f"%{defect_keyword}%")
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
            where_parts.append("dr.created_at >= ?")
            params.append(start_dt.strftime("%Y-%m-%d 00:00:00"))
        except Exception:
            where_parts.append("date(dr.created_at) >= date(?)")
            params.append(start_date)
    if end_date:
        # 结束日期采用“次日 00:00:00 前”，确保当天整日数据都能被包含
        try:
            next_day = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
            where_parts.append("dr.created_at < ?")
            params.append(next_day.strftime("%Y-%m-%d 00:00:00"))
        except Exception:
            where_parts.append("date(dr.created_at) <= date(?)")
            params.append(end_date)
    if viewer_role != "admin":
        where_parts.append("dr.user_id = ?")
        params.append(viewer_user_id)
    if where_parts:
        sql += " WHERE " + " AND ".join(where_parts)
    sql += " ORDER BY dr.id DESC LIMIT ? "
    params.append(limit)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def delete_record(record_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM detection_records WHERE id = ?", (record_id,))


def delete_records(record_ids: Iterable[int]) -> int:
    ids = [int(x) for x in (record_ids or []) if str(x).strip()]
    if not ids:
        return 0
    placeholders = ",".join(["?"] * len(ids))
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM detection_records WHERE id IN ({placeholders})", ids)
        return int(cur.rowcount or 0)


def add_feedback(record_id: int, box_index: int, comment: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO feedback(record_id, box_index, is_misdetection, comment) VALUES (?, ?, 1, ?)",
            (record_id, box_index, comment),
        )
