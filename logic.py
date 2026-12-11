"""Pure business logic: validation, โต๊ด expansion, threshold checks and summaries.

Nothing in this module talks to Supabase or Streamlit, so it can be tested on its own.
"""

from datetime import date, datetime, time, timedelta
from itertools import permutations

import pandas as pd

TYPES = ["บน", "ล่าง"]
PATTERNS = ["ตรง", "โต๊ด"]

# ตัวเลือก "ประเภท" ในฟอร์มบันทึก: รวม Type + Pattern ไว้ช่องเดียว (โต๊ดมีแค่ตัวบน)
KINDS = {"บน": ("บน", "ตรง"), "ล่าง": ("ล่าง", "ตรง"), "โต๊ด": ("บน", "โต๊ด")}

# (digit_length, type, pattern): every category that can have a threshold
CATEGORIES = [
    (3, "บน", "ตรง"),
    (3, "บน", "โต๊ด"),
    (3, "ล่าง", "ตรง"),
    (2, "บน", "ตรง"),
    (2, "ล่าง", "ตรง"),
]

# โต๊ดซื้อได้เฉพาะ 3 ตัวบน (เลข 2 หลักและตัวล่างมีแค่ตรง)
def tod_allowed(number: str, type_: str) -> bool:
    return type_ == "บน" and len(number) != 2


# Each number is counted separately inside its own (number, type, pattern) group
GROUP_KEYS = ["number", "type", "pattern"]

PURCHASE_COLUMNS = ["id", "draw_id", "batch_id", "buyer_name", "number", "amount", "type", "pattern", "created_at"]

# Threshold ของงวดแรกสุด (งวดถัดไปจะก๊อปค่าจากงวดก่อนหน้า)
DEFAULT_THRESHOLDS = {
    (3, "บน", "ตรง"): 500,
    (3, "บน", "โต๊ด"): 2000,
    (3, "ล่าง", "ตรง"): 500,
    (2, "บน", "ตรง"): 1000,
    (2, "ล่าง", "ตรง"): 1000,
}


# ---------------------------------------------------------------- งวด (draws)
# หวยออกวันที่ 1 และ 16 ของทุกเดือน ถ้างวดไหนเลื่อน แอดมินแก้วันออกเองในหน้าตั้งค่า
DRAW_DAYS = (1, 16)

THAI_MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


def thai_date(d: date) -> str:
    """date(2026, 12, 17) -> '17 ธ.ค. 69' (พ.ศ. 2 หลัก)"""
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {(d.year + 543) % 100:02d}"


def next_default_draw(after: date) -> date:
    """วันออกตามปกติวันแรกที่อยู่หลัง `after`"""
    for month_offset in range(3):
        y, m = after.year + (after.month - 1 + month_offset) // 12, (after.month - 1 + month_offset) % 12 + 1
        for day in DRAW_DAYS:
            d = date(y, m, day)
            if d > after:
                return d
    raise ValueError(after)  # unreachable: there is always a draw within 2 months


def draw_closes_at(draw_date: date, close_time: time, tz) -> datetime:
    """เวลาที่งวดนี้ปิด และงวดถัดไปเริ่ม"""
    return datetime.combine(draw_date, close_time, tzinfo=tz)


def draw_for(now: datetime, close_time: time) -> date:
    """งวดที่รายการซึ่งบันทึกตอน `now` ควรเข้า: วันออกแรกที่ยังไม่ถึงเวลาปิด"""
    d = next_default_draw(now.date() - timedelta(days=1))
    while draw_closes_at(d, close_time, now.tzinfo) <= now:
        d = next_default_draw(d)
    return d

# กำหนดประเภทตัวเลขที่ซื้อ
def category_label(digit_length: int, type_: str, pattern: str) -> str:
    label = f"{digit_length} ตัว{type_}"
    return f"{label} {pattern}" if digit_length == 3 else label

# สร้างเลขสลัดทั้งหมดที่เป็นไปได้
def expand_numbers(number: str, pattern: str) -> list[str]:
    if pattern == "โต๊ด":
        return sorted({"".join(p) for p in permutations(number)}) # สลับตำแหน่งทั้งหมดที่เป็นไปได้
    return [number]

# ตรวจสอบ input
def validate_entry(buyer: str, number: str, amount, type_: str, pattern: str) -> list[str]:
    errors = []
    # ลืมกรอกชื่อผู้ซื้อ
    if not buyer.strip():
        errors.append("กรุณากรอกชื่อคนซื้อ")
    # ใส่เลขไม่ถูกต้อง
    if not (number.isascii() and number.isdigit() and len(number) in (2, 3)):
        errors.append("เลขต้องเป็นตัวเลข 2 หรือ 3 หลัก")
    # ใส่จำนวนซื้อไม่ถูกต้อง
    if amount is None or int(amount) <= 0:
        errors.append("จำนวนต้องมากกว่า 0")
    # ใส่ประเภทไม่ถูกต้อง
    if type_ not in TYPES:
        errors.append("กรุณาเลือก Type")
    # ใส่รูปแบบไม่ถูกต้อง
    if pattern not in PATTERNS:
        errors.append("กรุณาเลือก Pattern")
    # ผิดหลักการซื้อโต๊ดเลข 2 หลัก
    if len(number) == 2 and pattern == "โต๊ด":
        errors.append("เลข 2 หลักไม่มีโต๊ด")
    # ตัวล่างไม่มีโต๊ด
    if type_ == "ล่าง" and pattern == "โต๊ด":
        errors.append("ตัวล่างไม่มีโต๊ด")
    return errors

# df ข้อมูลการซื้อทั้งหมด
def annotate(df: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    df = df.copy()
    extra = ["digit_length", "category", "limit", "group_total", "alert", "over_by"]
    # สร้าง df เปล่าๆถ้าไม่มีข้อมูล
    if df.empty:
        for col in extra:
            df[col] = pd.Series(dtype="object")
        df["alert"] = df["alert"].astype(bool)
        return df

    df["digit_length"] = df["number"].str.len() # หาความยาวของตัวเลข
    df["category"] = [ # สร้าง label ของ category
        category_label(d, t, p) for d, t, p in zip(df["digit_length"], df["type"], df["pattern"])
    ]
    df["limit"] = [ # ดึงค่า threshold ของแต่ละ category
        thresholds.get((d, t, p)) for d, t, p in zip(df["digit_length"], df["type"], df["pattern"])
    ]
    df["limit"] = pd.to_numeric(df["limit"], errors="coerce") # แปลงเป็นตัวเลข

    df = df.sort_values(["created_at", "id"], kind="stable") # เรียงข้อมูลใหม่ตามเวลาที่สร้างและ id จากน้อยไปมากแบบรักษาลำดับเดิม
    df["group_total"] = df.groupby(GROUP_KEYS)["amount"].transform("sum") # คำนวณผลรวมของกลุ่มที่มีเลข ประเภท และรูปแบบเดียวกัน
    is_latest = ~df.duplicated(GROUP_KEYS, keep="last") # df ของข้อมูลล่าสุดของแต่ละกลุ่ม
    df["alert"] = is_latest & df["limit"].notna() & (df["group_total"] > df["limit"]) # ฟ้องถ้าข้อมูลล่าสุดของกลุ่มนั้นเกิน limit
    df["over_by"] = (df["group_total"] - df["limit"]).where(df["alert"]) # คำนวณว่าเกินมาเท่าไหร่
    return df

# df สรุปข้อมูลของแต่ละเลข
def number_summary(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["number", "type", "pattern", "category", "buyers", "buyer_count", "total", "limit", "over_by"]
    # สร้าง df เปล่าๆถ้าไม่มีข้อมูล
    if df.empty:
        return pd.DataFrame(columns=cols)

    per_buyer = df.groupby(GROUP_KEYS + ["category", "buyer_name"], as_index=False)["amount"].sum() # จำนวนซื้อต่อคนต่อเลขต่อประเภทต่อรูปแบบ
    rows = []
    for key, g in per_buyer.groupby(GROUP_KEYS + ["category"], sort=False):
        g = g.sort_values("amount", ascending=False)
        rows.append(
            {
                "number": key[0],
                "type": key[1],
                "pattern": key[2],
                "category": key[3],
                "buyers": ", ".join(f"{b} ({a:,})" for b, a in zip(g["buyer_name"], g["amount"])),
                "buyer_count": len(g),
                "total": int(g["amount"].sum()),
            }
        )
    out = pd.DataFrame(rows)
    limits = df.drop_duplicates(GROUP_KEYS)[GROUP_KEYS + ["limit"]]
    out = out.merge(limits, on=GROUP_KEYS, how="left")
    out["over_by"] = (out["total"] - out["limit"]).where(out["total"] > out["limit"])
    return out.sort_values(["total", "number"], ascending=[False, True]).reset_index(drop=True)[cols]

# df สรุปข้อมูลของแต่ละเลขต่อคน
def buyers_of(df: pd.DataFrame, number: str, type_: str, pattern: str) -> pd.DataFrame:
    g = df[(df["number"] == number) & (df["type"] == type_) & (df["pattern"] == pattern)]
    return (
        g.groupby("buyer_name", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    )

# df สรุปข้อมูลของแต่ละคน
def person_summary(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return (
            pd.DataFrame(columns=["buyer_name", "numbers", "total", "paid"]),
            pd.DataFrame(columns=["buyer_name", "number", "category", "amount"]),
        )
    detail = (
        df.groupby(["buyer_name", "number", "category"], as_index=False)["amount"]
        .sum()
        .sort_values(["buyer_name", "number", "category"])
        .reset_index(drop=True)
    )
    totals = df.groupby("buyer_name").agg(numbers=("number", "count"), total=("amount", "sum"))
    paid = df.drop_duplicates("batch_id").groupby("buyer_name")["amount"].sum().rename("paid")
    totals = totals.join(paid).reset_index().sort_values("total", ascending=False).reset_index(drop=True)
    return totals, detail


def search(df: pd.DataFrame, query: str) -> pd.DataFrame:
    query = (query or "").strip()
    if not query or df.empty:
        return df
    # search results
    mask = df.astype(str).apply(lambda col: col.str.contains(query, case=False, regex=False)).any(axis=1)
    return df[mask]
