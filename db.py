"""Supabase access. Everything is per งวด (draw). Reads are cached briefly; call clear_cache() after every write."""

from datetime import date

import pandas as pd
import streamlit as st
from supabase import Client, create_client

from logic import PURCHASE_COLUMNS

PAGE_SIZE = 1000  # Supabase returns at most 1000 rows per request


@st.cache_resource
def get_client() -> Client:
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


# ---------------------------------------------------------------- งวด
@st.cache_data(ttl=5, show_spinner=False)
def fetch_draws() -> list[dict]:
    """All draws, oldest first: [{"id": ..., "draw_date": date}, ...]"""
    res = get_client().table("draws").select("id,draw_date").order("draw_date").execute()
    return [{"id": r["id"], "draw_date": date.fromisoformat(r["draw_date"])} for r in res.data]


def create_draw(draw_date: date, thresholds: dict) -> None:
    """Add a draw with its starting thresholds. Safe if another device creates the same draw at the same time."""
    client = get_client()
    client.table("draws").upsert(
        {"draw_date": draw_date.isoformat()}, on_conflict="draw_date", ignore_duplicates=True
    ).execute()
    draw_id = client.table("draws").select("id").eq("draw_date", draw_date.isoformat()).execute().data[0]["id"]
    rows = [
        {"draw_id": draw_id, "digit_length": d, "type": t, "pattern": p, "limit_amount": int(v)}
        for (d, t, p), v in thresholds.items()
    ]
    client.table("thresholds").upsert(
        rows, on_conflict="draw_id,digit_length,type,pattern", ignore_duplicates=True
    ).execute()


def update_draw_date(draw_id: str, draw_date: date) -> None:
    get_client().table("draws").update({"draw_date": draw_date.isoformat()}).eq("id", draw_id).execute()


# ---------------------------------------------------------------- purchases
@st.cache_data(ttl=5, show_spinner=False)
def fetch_purchases(draw_id: str) -> pd.DataFrame:
    client = get_client()
    rows, start = [], 0
    while True:
        res = (
            client.table("purchases")
            .select(",".join(PURCHASE_COLUMNS))
            .eq("draw_id", draw_id)
            .order("created_at")
            .order("id")
            .range(start, start + PAGE_SIZE - 1)
            .execute()
        )
        rows.extend(res.data)
        if len(res.data) < PAGE_SIZE:
            break
        start += PAGE_SIZE
    df = pd.DataFrame(rows, columns=PURCHASE_COLUMNS)
    df["number"] = df["number"].astype(str)
    df["amount"] = df["amount"].astype(int)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True, format="ISO8601")
    return df


def insert_purchases(rows: list[dict]) -> None:
    get_client().table("purchases").insert(rows).execute()


def delete_batch(batch_id: str) -> None:
    get_client().table("purchases").delete().eq("batch_id", batch_id).execute()


def replace_batch(old_ids: list[str], rows: list[dict]) -> None:
    """Edit one entry: insert the corrected rows first, then delete the old ones.

    Inserting first means a failure can leave a duplicate but never loses the entry.
    """
    client = get_client()
    client.table("purchases").insert(rows).execute()
    client.table("purchases").delete().in_("id", old_ids).execute()


def delete_draw_purchases(draw_id: str) -> None:
    get_client().table("purchases").delete().eq("draw_id", draw_id).execute()


# ---------------------------------------------------------------- thresholds
@st.cache_data(ttl=5, show_spinner=False)
def fetch_thresholds(draw_id: str) -> dict:
    res = (
        get_client()
        .table("thresholds")
        .select("digit_length,type,pattern,limit_amount")
        .eq("draw_id", draw_id)
        .execute()
    )
    return {(r["digit_length"], r["type"], r["pattern"]): r["limit_amount"] for r in res.data}


def save_thresholds(draw_id: str, values: dict) -> None:
    rows = [
        {"draw_id": draw_id, "digit_length": d, "type": t, "pattern": p, "limit_amount": int(v)}
        for (d, t, p), v in values.items()
    ]
    get_client().table("thresholds").upsert(rows, on_conflict="draw_id,digit_length,type,pattern").execute()


def clear_cache() -> None:
    fetch_draws.clear()
    fetch_purchases.clear()
    fetch_thresholds.clear()
