import hmac # secure password
import math
import uuid # batch id
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st # UI

import db
import ui
from logic import (
    CATEGORIES,
    DEFAULT_THRESHOLDS,
    KINDS,
    PATTERNS,
    TYPES,
    annotate,
    buyers_of,
    category_label,
    draw_closes_at,
    draw_for,
    expand_numbers,
    next_default_draw,
    number_summary,
    person_summary,
    search,
    thai_date,
    validate_entry,
)

st.set_page_config(page_title="Lottery Checker", page_icon="📝", layout="wide")
ui.inject_styles()

PER_PAGE = 25
TZ = "Asia/Bangkok"
ALERT_BG = "background-color: rgba(239, 68, 68, 0.16)"
ALERT_TEXT = "color: #B91C1C; font-weight: 700"  # the warning cell itself: bold dark red
LIVE_EVERY = "8s"  # how often the page checks for changes made on other devices
TZINFO = ZoneInfo(TZ)
# งวดปิดรับ และงวดถัดไปเริ่ม เวลานี้ของวันหวยออก (ช่วงเช้าวันหวยออกยังรับซื้อของงวดนั้นอยู่)
DRAW_CLOSE = time(15, 0)


# ---------------------------------------------------------------- login
def check_password() -> bool:
    if st.session_state.get("authenticated"):
        return True
    with st.container(border=True, key="login_card"):
        st.markdown("## 📝 Lottery Checker")
        with st.form("login", border=False):
            password = st.text_input("รหัสผ่าน", type="password")
            if st.form_submit_button("เข้าสู่ระบบ", type="primary", width="stretch"):
                if hmac.compare_digest(password.encode(), st.secrets["APP_PASSWORD"].encode()):
                    st.session_state.authenticated = True
                    st.rerun()
                st.error("รหัสผ่านไม่ถูกต้อง")
    return False


if not check_password():
    st.stop()

ui.inject_keyboard_script(threshold_count=len(CATEGORIES))


# ---------------------------------------------------------------- helpers
def fmt_int(v) -> str:
    return "-" if v is None or pd.isna(v) else f"{int(v):,}"


def fmt_time(ts) -> str:
    return ts.tz_convert(TZ).strftime("%d/%m %H:%M")


def paginate(df: pd.DataFrame, key: str) -> pd.DataFrame:
    pages = max(1, math.ceil(len(df) / PER_PAGE))
    if st.session_state.get(key, 1) > pages:
        st.session_state[key] = 1
    col1, col2 = st.columns([1, 2], vertical_alignment="bottom")
    page = col1.number_input("หน้า", min_value=1, max_value=pages, step=1, key=key)
    col2.caption(f"หน้า {page} / {pages} · ทั้งหมด {len(df):,} รายการ")
    start = (page - 1) * PER_PAGE
    return df.iloc[start : start + PER_PAGE]


def highlight_rows(df: pd.DataFrame, flag: pd.Series, text_col: str | None = None):
    """Tint flagged rows red; `text_col` (if given) also gets bold dark-red text."""
    flags = flag.reindex(df.index).fillna(False)

    def style(r):
        if not flags[r.name]:
            return [""] * len(r)
        return [f"{ALERT_BG}; {ALERT_TEXT}" if c == text_col else ALERT_BG for c in r.index]

    return df.style.apply(style, axis=1)


def now_local() -> datetime:
    return datetime.now(TZINFO)


def closes_at(draw: dict) -> datetime:
    return draw_closes_at(draw["draw_date"], DRAW_CLOSE, TZINFO)


def current_draw() -> dict:
    """The งวด that is open now. When the latest one has closed, create the next one,
    starting with a copy of the latest one's thresholds."""
    draws = db.fetch_draws()
    now = now_local()
    if draws and now < closes_at(draws[-1]):
        return draws[-1]
    new_date = draw_for(now, DRAW_CLOSE)
    start = dict(DEFAULT_THRESHOLDS)
    if draws:
        while new_date <= draws[-1]["draw_date"]:
            new_date = next_default_draw(new_date)
        prev = db.fetch_thresholds(draws[-1]["id"])
        start.update({k: v for k, v in prev.items() if k in DEFAULT_THRESHOLDS})
    db.create_draw(new_date, start)
    db.clear_cache()
    return next(d for d in db.fetch_draws() if d["draw_date"] == new_date)


def threshold_alerts(batch_id: str, draw_id: str) -> list[str]:
    """Warnings for numbers in this entry that are now over their threshold."""
    fresh = annotate(db.fetch_purchases(draw_id), db.fetch_thresholds(draw_id))
    hits = fresh[(fresh["batch_id"] == batch_id) & fresh["alert"]]
    return [
        f"เลข {r.number} ({r.category}) เกิน Threshold {fmt_int(r.over_by)} · รวม {fmt_int(r.group_total)} / {fmt_int(r.limit)}"
        for r in hits.itertuples()
    ]


def show_messages(key: str):
    """Show messages saved before the last rerun (st.session_state[key] = (kind, [messages]))."""
    saved = st.session_state.pop(key, None)
    if saved:
        kind, messages = saved
        for m in messages:
            getattr(st, kind)(m)
    for m in st.session_state.pop(f"{key}_alerts", []):
        st.warning(m, icon="⚠️")


def data_signature(purchases: pd.DataFrame, thresholds: dict, draws: list[dict]) -> int:
    """Changes whenever a purchase is added, edited or deleted, a threshold changes, or a งวด is added or moved."""
    ids = int(pd.util.hash_pandas_object(purchases["id"], index=False).sum()) if len(purchases) else 0
    draw_key = tuple((d["id"], d["draw_date"]) for d in draws)
    return hash((len(purchases), ids, tuple(sorted(thresholds.items())), draw_key))


# ---------------------------------------------------------------- data
try:
    cur = current_draw()
    draws = db.fetch_draws()
    # view_draw_id: None = follow the current งวด (moves on by itself when a new งวด starts)
    view_id = st.session_state.get("view_draw_id") or cur["id"]
    if view_id not in {d["id"] for d in draws}:
        st.session_state.view_draw_id, view_id = None, cur["id"]
    view = next(d for d in draws if d["id"] == view_id)
    is_current = view_id == cur["id"]
    purchases = db.fetch_purchases(view_id)
    thresholds = db.fetch_thresholds(view_id)
except Exception as e:  # noqa: BLE001 - show any connection problem to the user
    st.error(f"เชื่อมต่อ Supabase ไม่ได้: {e}")
    st.stop()

st.session_state.shown_current_id = cur["id"]
st.session_state.data_sig = data_signature(purchases, thresholds, draws)
data = annotate(purchases, thresholds)
summary = number_summary(data)
over = summary[summary["over_by"].notna()]
totals, detail = person_summary(data)


@st.fragment(run_every=LIVE_EVERY)
def live_watch():
    """Reload the page when another device changes the data, or when the current งวด
    closes (paused while editing a row)."""
    try:
        sig = data_signature(db.fetch_purchases(view_id), db.fetch_thresholds(view_id), db.fetch_draws())
    except Exception:  # noqa: BLE001 - a failed check just waits for the next one
        return
    draw_closed = now_local() >= closes_at(cur)
    if (sig != st.session_state.get("data_sig") or draw_closed) and not st.session_state.get("editing"):
        st.rerun(scope="app")


# ---------------------------------------------------------------- banner + navbar
if is_current:
    subtitle = (
        f"งวดวันที่ {thai_date(cur['draw_date'])} · ปิดรับ {thai_date(cur['draw_date'])} "
        f"เวลา {DRAW_CLOSE:%H:%M} น. แล้วขึ้นงวดใหม่ให้เอง"
    )
else:
    subtitle = f"📁 งวดวันที่ {thai_date(view['draw_date'])} · งวดเก่า ดูได้อย่างเดียว"
ui.hero(
    subtitle,
    archived=not is_current,
    stats=[
        (f"{len(data):,}", "รายการ", False),
        (fmt_int(data["amount"].sum()), "ยอดรวมตามเลข", False),
        (fmt_int(totals["paid"].sum()), "ยอดเงินจริง", False),
        (f"{len(totals):,}", "คนซื้อ", False),
        (f"{len(over):,}", "เลขที่เกิน Threshold", len(over) > 0),
    ],
)


def go_to_draw(draw_id: str | None):
    """Switch which งวด the page shows (None = the current one)."""
    st.session_state.view_draw_id = draw_id
    st.session_state.h_ver = st.session_state.get("h_ver", 0) + 1  # clear the History row selection
    st.session_state.h_page = 1


def render_draw_picker():
    ids = [d["id"] for d in reversed(draws)]  # newest first
    dates = {d["id"]: d["draw_date"] for d in draws}
    c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
    choice = c1.selectbox(
        "งวด",
        ids,
        index=ids.index(view_id),
        format_func=lambda i: f"{thai_date(dates[i])}{' · งวดปัจจุบัน' if i == cur['id'] else ''}",
        key=f"draw_pick_{view_id}",
    )
    if choice != view_id:
        go_to_draw(None if choice == cur["id"] else choice)
        st.rerun()
    if not is_current:
        c2.button("↩ กลับไปงวดปัจจุบัน", on_click=go_to_draw, args=(None,))


render_draw_picker()
ui.navbar(len(over), has_entry=is_current)
live_watch()


# ---------------------------------------------------------------- entry form
for k, v in {"f_buyer": "", "f_number": "", "f_amount": 10, "f_kind": "บน"}.items():
    st.session_state.setdefault(k, v)
    # Streamlit forgets a box's value on any run where the box isn't on the page (e.g. while
    # viewing an old งวด). Writing it back every run keeps what was typed.
    st.session_state[k] = st.session_state[k]


def on_save():
    s = st.session_state
    buyer, number = s.f_buyer.strip(), s.f_number.strip()
    amount = s.f_amount
    type_, pattern = KINDS[s.f_kind]
    errors = validate_entry(buyer, number, amount, type_, pattern)
    if errors:
        s.entry_msg = ("error", errors)
        return

    numbers = expand_numbers(number, pattern)
    batch_id = str(uuid.uuid4())
    rows = [
        {"batch_id": batch_id, "buyer_name": buyer, "number": n, "amount": int(amount), "type": type_, "pattern": pattern}
        for n in numbers
    ]
    try:
        draw = current_draw()  # checked again now: the งวด may have closed since the page loaded
        for r in rows:
            r["draw_id"] = draw["id"]
        db.insert_purchases(rows)
    except Exception as e:  # noqa: BLE001
        s.entry_msg = ("error", [f"บันทึกไม่สำเร็จ: {e}"])
        return
    db.clear_cache()

    label = category_label(len(number), type_, pattern)
    messages = [f"บันทึกแล้ว: {buyer} · {label} · {', '.join(numbers)} · {int(amount):,} ({len(rows)} รายการ)"]
    if draw["id"] != s.get("shown_current_id"):
        messages.append(f"งวดก่อนปิดรับไปแล้ว รายการนี้จึงเข้างวด {thai_date(draw['draw_date'])}")
        s.view_draw_id = None
    s.entry_msg = ("success", messages)
    s.entry_msg_alerts = threshold_alerts(batch_id, draw["id"])
    s.f_number = ""  # keep buyer, amount and ประเภท for fast repeated entry


def render_entry():
    st.subheader("✍️ บันทึก", anchor="entry")
    st.text_input("ชื่อคนซื้อ", key="f_buyer", placeholder="ชื่อ แล้วกด Enter")
    c1, c2 = st.columns(2)
    c1.text_input("เลขที่ซื้อ (2-3 หลัก)", key="f_number", max_chars=3, placeholder="เช่น 123")
    c2.number_input("จำนวน", min_value=1, step=1, key="f_amount")
    # เลข 2 หลักไม่มีโต๊ด: switch to บน
    num = st.session_state.f_number.strip()
    if len(num) == 2 and st.session_state.f_kind == "โต๊ด":
        st.session_state.f_kind = "บน"
    labels = {"บน": "1 · บน", "ล่าง": "2 · ล่าง", "โต๊ด": "3 · โต๊ด"}
    st.radio("ประเภท", list(KINDS), key="f_kind", horizontal=True, format_func=labels.get)

    # Read-back of what Enter will save: the last check before saving
    if num.isdigit() and len(num) in (2, 3):
        type_, pattern = KINDS[st.session_state.f_kind]
        numbers = expand_numbers(num, pattern)
        who = st.session_state.f_buyer.strip() or "(ยังไม่ใส่ชื่อ)"
        extra = f" ({len(numbers)} รายการ)" if len(numbers) > 1 else ""
        st.info(
            f"จะบันทึก: **{who}** · **{', '.join(numbers)}** · {category_label(len(num), type_, pattern)}"
            f" · **{int(st.session_state.f_amount):,}**{extra}",
            icon="📋",
        )
    if len(num) == 2:
        # ui.py looks for this box and disables the โต๊ด option while it is on the page
        with st.container(key="no_tod_flag"):
            st.caption("เลข 2 หลักไม่มีโต๊ด")

    st.button("💾 บันทึก", type="primary", on_click=on_save, width="stretch", key="save_btn")
    st.caption("⌨️ Enter ไปช่องถัดไป · ที่ช่องประเภทกด 1 / 2 / 3 (หรือ ← →) แล้ว Enter = บันทึก · Shift+Tab ย้อนกลับ")
    show_messages("entry_msg")


# ---------------------------------------------------------------- history
def render_history(read_only: bool = False):
    st.subheader("📜 History", anchor="history")
    q = st.text_input("🔍 ค้นหา (ชื่อ / เลข / ประเภท)", key="h_q")
    hist = data.sort_values(["created_at", "id"], ascending=False)
    view = pd.DataFrame(
        {
            "เวลา": hist["created_at"].map(fmt_time),
            "ชื่อ": hist["buyer_name"],
            "เลข": hist["number"],
            "ประเภท": hist["category"],
            "จำนวน": hist["amount"],
            "แจ้งเตือน": [
                f"🚨 {n} ({c}) เกิน {fmt_int(o)}" if a else ""
                for a, n, c, o in zip(hist["alert"], hist["number"], hist["category"], hist["over_by"])
            ],
        },
        index=hist.index,
    )
    show_messages("h_msg")

    page_df = paginate(search(view, q), "h_page")
    styled = highlight_rows(page_df, data["alert"], text_col="แจ้งเตือน")
    widths = {
        "เวลา": st.column_config.TextColumn(width=90),
        "เลข": st.column_config.TextColumn(width=55),
        "จำนวน": st.column_config.NumberColumn(width=70),
        "แจ้งเตือน": st.column_config.TextColumn(width=240),
    }
    if read_only:
        st.dataframe(styled, hide_index=True, width="stretch", column_config=widths)
        st.session_state.editing = False
        return

    # Changing the key after an edit or delete clears the row selection
    table_ver = st.session_state.setdefault("h_ver", 0)
    event = st.dataframe(
        styled,
        hide_index=True,
        width="stretch",
        column_config=widths,
        on_select="rerun",
        selection_mode="single-row",
        key=f"h_table_{table_ver}",
    )

    selected = event.selection.rows if event else []
    st.session_state.editing = bool(selected)  # pause live updates while a row is open
    if not selected:
        st.caption("แตะที่แถวเพื่อแก้ไขหรือลบรายการ แล้วเลื่อนลงมาด้านล่าง")
        return
    render_edit_panel(data.loc[page_df.index[selected[0]]])


def render_edit_panel(row):
    bid = row.batch_id
    batch = data[data["batch_id"] == bid]

    def done(message: str, alerts: list[str] | None = None):
        db.clear_cache()
        st.session_state.h_msg = ("success", [message])
        st.session_state.h_msg_alerts = alerts or []
        st.session_state.h_ver += 1
        st.session_state.editing = False
        st.rerun()

    with st.container(border=True):
        st.markdown(f"#### ✏️ แก้ไขรายการ\nบันทึกเมื่อ {fmt_time(row.created_at)}")
        if len(batch) > 1:
            st.info(
                f"รายการนี้มาจากโต๊ดครั้งเดียวกัน {len(batch)} ตัว ({', '.join(sorted(batch['number']))}) "
                "การแก้ไขหรือลบจะมีผลกับทั้งชุด ถ้าแก้เลข ระบบจะแตกโต๊ดใหม่ให้"
            )

        with st.form(f"edit_{bid}"):
            e_buyer = st.text_input("ชื่อคนซื้อ", value=row.buyer_name, key=f"e_buyer_{bid}")
            c1, c2 = st.columns(2)
            e_number = c1.text_input("เลข", value=row.number, max_chars=3, key=f"e_number_{bid}")
            e_amount = c2.number_input("จำนวน", min_value=1, step=1, value=int(row.amount), key=f"e_amount_{bid}")
            c3, c4 = st.columns(2)
            e_type = c3.radio("Type", TYPES, index=TYPES.index(row.type), horizontal=True, key=f"e_type_{bid}")
            e_pattern = c4.radio(
                "Pattern", PATTERNS, index=PATTERNS.index(row.pattern), horizontal=True, key=f"e_pattern_{bid}"
            )
            st.caption("โต๊ดเลือกได้เฉพาะ 3 ตัวบน")
            submitted = st.form_submit_button("💾 บันทึกการแก้ไข", type="primary", width="stretch")

        if submitted:
            e_buyer, e_number = e_buyer.strip(), e_number.strip()
            errors = validate_entry(e_buyer, e_number, e_amount, e_type, e_pattern)
            for err in errors:
                st.error(err)
            if not errors:
                # Keep the original time so the entry stays in the same place in History
                new_rows = [
                    {
                        "draw_id": row.draw_id,
                        "batch_id": bid,
                        "buyer_name": e_buyer,
                        "number": n,
                        "amount": int(e_amount),
                        "type": e_type,
                        "pattern": e_pattern,
                        "created_at": row.created_at.isoformat(),
                    }
                    for n in expand_numbers(e_number, e_pattern)
                ]
                try:
                    db.replace_batch(batch["id"].tolist(), new_rows)
                except Exception as e:  # noqa: BLE001
                    st.error(f"แก้ไขไม่สำเร็จ: {e}")
                else:
                    label = category_label(len(e_number), e_type, e_pattern)
                    db.clear_cache()
                    done(
                        f"แก้ไขแล้ว: {e_buyer} · {label} · {', '.join(r['number'] for r in new_rows)} · {int(e_amount):,}",
                        threshold_alerts(bid, row.draw_id),
                    )

        st.divider()
        confirm = st.checkbox(f"ยืนยันลบรายการนี้ ({len(batch)} รายการ)", key=f"del_{bid}")
        if st.button("🗑 ลบรายการนี้", disabled=not confirm, key=f"del_btn_{bid}"):
            try:
                db.delete_batch(bid)
            except Exception as e:  # noqa: BLE001
                st.error(f"ลบไม่สำเร็จ: {e}")
            else:
                done(f"ลบแล้ว: {row.buyer_name} · {row.category} · {', '.join(sorted(batch['number']))}")


# ---------------------------------------------------------------- over threshold
def render_over():
    st.subheader("🚨 เกิน Threshold", anchor="over")
    if over.empty:
        st.success("ตอนนี้ไม่มีเลขที่เกิน Threshold")
        return
    m1, m2 = st.columns(2)
    m1.metric("จำนวนเลขที่เกิน", f"{len(over):,}")
    m2.metric("ยอดที่เกินรวม", fmt_int(over["over_by"].sum()))
    q = st.text_input("🔍 ค้นหา", key="o_q")
    view = pd.DataFrame(
        {
            "เลข": over["number"],
            "ประเภท": over["category"],
            "รวม": over["total"],
            "Threshold": over["limit"].map(fmt_int),
            "เกิน": over["over_by"].astype(int),
            "ผู้ซื้อ": over["buyers"],
        }
    ).sort_values("เกิน", ascending=False)
    st.dataframe(search(view, q), hide_index=True, width="stretch")


# ---------------------------------------------------------------- per-number summary
def render_numbers():
    st.subheader("🔢 สรุปตามเลข", anchor="numbers")
    q = st.text_input("🔍 ค้นหา (เลข / ชื่อ / ประเภท)", key="n_q")
    view = pd.DataFrame(
        {
            "เลข": summary["number"],
            "ประเภท": summary["category"],
            "ผู้ซื้อ": summary["buyers"],
            "รวม": summary["total"],
            "Threshold": summary["limit"].map(fmt_int),
            "สถานะ": ["🚨 เกิน" if pd.notna(o) else "✅ ปกติ" for o in summary["over_by"]],
            "เกิน": summary["over_by"].map(lambda v: fmt_int(v) if pd.notna(v) else ""),
        }
    )
    view = search(view, q)
    event = st.dataframe(
        highlight_rows(view, summary["over_by"].notna()),
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="n_table",
    )
    selected = event.selection.rows if event else []
    if not selected:
        st.caption("แตะที่แถวเพื่อดูรายละเอียดของเลขนั้น")
        return
    r = summary.loc[view.index[selected[0]]]
    with st.container(border=True):
        st.markdown(f"#### เลข {r.number} · {r.category}")
        m1, m2, m3 = st.columns(3)
        m1.metric("รวม", fmt_int(r.total))
        m2.metric("Threshold", fmt_int(r.limit))
        m3.metric("เกิน", fmt_int(r.over_by) if pd.notna(r.over_by) else "ไม่เกิน")
        st.dataframe(
            buyers_of(data, r.number, r.type, r.pattern).rename(columns={"buyer_name": "ชื่อ", "amount": "จำนวน"}),
            hide_index=True,
            width="stretch",
        )


# ---------------------------------------------------------------- per-person summary
def render_people():
    st.subheader("👤 สรุปตามคน", anchor="people")
    m1, m2, m3 = st.columns(3)
    m1.metric("จำนวนคน", f"{len(totals):,}")
    m2.metric("รวมทุกคน (ตามเลข)", fmt_int(totals["total"].sum()))
    m3.metric("ยอดเงินจริงทุกคน", fmt_int(totals["paid"].sum()))
    st.caption("“รวมตามเลข” นับทุกตัวที่แตกจากโต๊ด · “ยอดเงินจริง” นับโต๊ดแต่ละครั้งเพียงครั้งเดียว")

    q = st.text_input("🔍 ค้นหา (ชื่อ / เลข / ประเภท)", key="p_q")
    left, right = st.columns([2, 3], gap="large")
    with left:
        st.markdown("**รวมต่อคน**")
        st.dataframe(
            search(
                totals.rename(
                    columns={"buyer_name": "ชื่อ", "numbers": "จำนวนเลข", "total": "รวมตามเลข", "paid": "ยอดเงินจริง"}
                ),
                q,
            ),
            hide_index=True,
            width="stretch",
        )
    with right:
        st.markdown("**รายละเอียด**")
        person = st.selectbox("เลือกคน", ["ทุกคน"] + totals["buyer_name"].tolist(), key="p_person")
        d = detail if person == "ทุกคน" else detail[detail["buyer_name"] == person]
        d = d.rename(columns={"buyer_name": "ชื่อ", "number": "เลข", "category": "ประเภท", "amount": "จำนวน"})
        st.dataframe(search(d, q), hide_index=True, width="stretch")


# ---------------------------------------------------------------- settings
def render_settings():
    st.subheader("⚙️ ตั้งค่า", anchor="settings")
    if is_current:
        render_draw_date()
    st.markdown(f"**Threshold ของงวด {thai_date(view['draw_date'])}**")
    if is_current:
        st.caption("งวดใหม่จะเริ่มด้วยค่าเดียวกับงวดนี้ แล้วค่อยปรับแยกได้")

    # Load this งวด's values into the boxes when the งวด or its saved values change
    shown_for = (view_id, tuple(sorted(thresholds.items())))
    if st.session_state.get("th_shown_for") != shown_for:
        for i, cat in enumerate(CATEGORIES):
            st.session_state[f"th_{i}"] = int(thresholds.get(cat, DEFAULT_THRESHOLDS[cat]))
        st.session_state.th_shown_for = shown_for

    # Plain inputs (not a form) so Enter moves box to box, then to the save button
    cols = st.columns(len(CATEGORIES))
    for i, (col, cat) in enumerate(zip(cols, CATEGORIES)):
        col.number_input(category_label(*cat), min_value=1, step=1, key=f"th_{i}", disabled=not is_current)
    if not is_current:
        st.caption("งวดเก่า ดูได้อย่างเดียว")
        render_logout()
        return

    def save_thresholds():
        values = {cat: st.session_state[f"th_{i}"] for i, cat in enumerate(CATEGORIES)}
        try:
            db.save_thresholds(view_id, values)
        except Exception as e:  # noqa: BLE001
            st.session_state.settings_msg = ("error", [f"บันทึกไม่สำเร็จ: {e}"])
            return
        db.clear_cache()
        st.session_state.settings_msg = ("success", ["บันทึก Threshold แล้ว"])

    st.button("💾 บันทึก Threshold", type="primary", on_click=save_thresholds, key="th_save")
    show_messages("settings_msg")

    with st.expander(f"🗑 ล้างข้อมูลการซื้อของงวด {thai_date(view['draw_date'])} (เช่น ลบข้อมูลทดสอบ)"):
        st.warning(
            f"จะลบข้อมูลการซื้อของงวดนี้ทั้งหมด {len(purchases):,} รายการ และกู้คืนไม่ได้ "
            "(งวดอื่นและ Threshold ไม่ถูกลบ)"
        )
        typed = st.text_input("พิมพ์คำว่า ลบทั้งหมด เพื่อยืนยัน", key="wipe_confirm")

        def wipe():
            db.delete_draw_purchases(view_id)
            db.clear_cache()
            st.session_state.wipe_confirm = ""

        st.button("ลบข้อมูลงวดนี้", disabled=typed.strip() != "ลบทั้งหมด", on_click=wipe)

    render_logout()


def render_draw_date():
    """Let the admin move this งวด's draw date when the lottery office shifts it."""
    key = f"draw_date_{cur['id']}"
    c1, c2 = st.columns([1, 2], vertical_alignment="bottom")
    c1.date_input("วันหวยออกงวดนี้", value=cur["draw_date"], format="DD/MM/YYYY", key=key)

    def save_draw_date():
        new = st.session_state[key]
        all_draws = db.fetch_draws()
        others = [d for d in all_draws if d["id"] != cur["id"]]
        if closes_at({"draw_date": new}) <= now_local():
            msg = ("error", [f"วันที่ {thai_date(new)} เลยเวลาปิดรับ ({DRAW_CLOSE:%H:%M} น.) ไปแล้ว"])
        elif others and new <= others[-1]["draw_date"]:
            msg = ("error", [f"ต้องเป็นวันหลังงวดก่อนหน้า ({thai_date(others[-1]['draw_date'])})"])
        else:
            try:
                db.update_draw_date(cur["id"], new)
            except Exception as e:  # noqa: BLE001
                msg = ("error", [f"บันทึกไม่สำเร็จ: {e}"])
            else:
                db.clear_cache()
                msg = ("success", [f"เปลี่ยนวันหวยออกงวดนี้เป็น {thai_date(new)} แล้ว"])
        st.session_state.draw_msg = msg

    c2.button("บันทึกวันหวยออก", on_click=save_draw_date)
    st.caption(
        "ปกติหวยออกวันที่ 1 และ 16 แอปคำนวณงวดถัดไปให้เอง ถ้าสำนักงานสลากฯ เลื่อนวันออก ให้แก้วันที่ตรงนี้"
    )
    show_messages("draw_msg")


def render_logout():
    if st.button("🚪 ออกจากระบบ"):
        st.session_state.clear()
        st.rerun()


# ---------------------------------------------------------------- page layout
# Wide screens: form and History side by side. Phones: they stack, form first.
if is_current:
    left, right = st.columns([5, 7], gap="medium")
    with left, st.container(border=True, key="card_entry"):
        render_entry()
    with right, st.container(border=True, key="card_history"):
        render_history()
else:
    # Old งวด: no entry form, and History can't be edited
    with st.container(border=True, key="card_history"):
        render_history(read_only=True)

for key, render in [
    ("card_over", render_over),
    ("card_numbers", render_numbers),
    ("card_people", render_people),
    ("card_settings", render_settings),
]:
    with st.container(border=True, key=key):
        render()
