"""Look and feel: page styling, the top banner, the navbar, and keyboard shortcuts for the entry form.

Streamlit has no built-in way to move focus with Enter or block letters while typing,
so a small script runs in the browser for those. Everything else is plain CSS.
"""

import html
import json

import streamlit as st

# Sections of the page: (anchor id, navbar label)
SECTIONS = [
    ("entry", "✍️ บันทึก"),
    ("history", "📜 History"),
    ("over", "🚨 เกิน Threshold"),
    ("numbers", "🔢 สรุปตามเลข"),
    ("people", "👤 สรุปตามคน"),
    ("settings", "⚙️ ตั้งค่า"),
]

CSS = """
/* Hide Streamlit's own top bar so our navbar can sit at the very top */
header[data-testid="stHeader"] { display: none; }
[data-testid="stMainBlockContainer"] { padding-top: 1rem; padding-bottom: 4rem; max-width: 1400px; }

/* Jumping to a section leaves room for the sticky navbar */
h1, h2, h3 { scroll-margin-top: 80px; }
html { scroll-behavior: smooth; }

/* ---- banner */
.lc-hero {
  background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 55%, #DB2777 100%);
  color: #fff; border-radius: 1.25rem; padding: 1.1rem 1.4rem;
  box-shadow: 0 10px 30px rgba(79, 70, 229, .25);
}
.lc-hero.archived { background: linear-gradient(135deg, #475569 0%, #64748B 100%);
  box-shadow: 0 10px 30px rgba(71, 85, 105, .25); }
.lc-hero h1 { color: #fff; font-size: 1.6rem; margin: 0; padding: 0; font-weight: 700; }
.lc-hero .sub { opacity: .85; font-size: .9rem; margin-top: .15rem; }
.lc-stats { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: .8rem; }
.lc-stat { background: rgba(255,255,255,.16); border: 1px solid rgba(255,255,255,.25);
  border-radius: .8rem; padding: .35rem .8rem; min-width: 7rem; }
.lc-stat b { display: block; font-size: 1.25rem; line-height: 1.3; }
.lc-stat span { font-size: .78rem; opacity: .9; }
.lc-stat.hot { background: #FDE68A; color: #7C2D12; border-color: #FBBF24; }
@media (max-width: 640px) {
  .lc-hero { padding: .9rem 1rem; }
  .lc-hero h1 { font-size: 1.35rem; }
  .lc-stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: .4rem; }
  .lc-stat { min-width: 0; padding: .3rem .55rem; }
  .lc-stat b { font-size: 1.05rem; }
  .lc-stat span { font-size: .7rem; }
}

/* ---- sticky navbar */
/* Streamlit wraps every container in a layout wrapper: the wrapper is what must stick */
[data-testid="stLayoutWrapper"]:has(> .st-key-navbar) { position: sticky; top: 0; z-index: 999; }
.st-key-navbar { background: #F6F7FB; padding: .45rem 0 .35rem; margin-top: -.25rem;
  box-shadow: 0 6px 12px -10px rgba(30,27,75,.25); }
.lc-nav { display: flex; gap: .4rem; overflow-x: auto; scrollbar-width: none; align-items: center; }
.lc-nav::-webkit-scrollbar { display: none; }
.lc-nav a { white-space: nowrap; text-decoration: none !important; color: #312E81 !important;
  background: #fff; border: 1px solid #DDE1F0; border-radius: 999px; padding: .38rem .9rem;
  font-size: .9rem; font-weight: 500; transition: all .15s; }
.lc-nav a:hover { background: #4F46E5; color: #fff !important; border-color: #4F46E5; }
.lc-nav .badge { background: #EF4444; color: #fff; border-radius: 999px; padding: 0 .45rem;
  margin-left: .3rem; font-size: .78rem; font-weight: 700; }
.lc-nav .live { margin-left: auto; white-space: nowrap; font-size: .78rem; color: #059669; padding-right: .25rem; }
.lc-nav .live i { display: inline-block; width: .5rem; height: .5rem; border-radius: 50%;
  background: #10B981; margin-right: .3rem; animation: lc-pulse 2s infinite; }
@keyframes lc-pulse { 0%,100% { opacity: 1; } 50% { opacity: .3; } }

/* ---- section cards */
[class*="st-key-card_"] { background: #fff; border-color: #E6E8F3 !important;
  box-shadow: 0 1px 2px rgba(30,27,75,.04), 0 8px 24px rgba(30,27,75,.05); }
[class*="st-key-card_"] h3 { padding-top: .2rem; }

/* ---- entry form */
.st-key-save_btn button { min-height: 3rem; font-size: 1.05rem; font-weight: 600;
  background: linear-gradient(135deg, #4F46E5, #7C3AED); border: none; }
.st-key-save_btn button:hover { filter: brightness(1.08); }
/* Typed digits are big and dark; the hint text stays small and pale so it can't be mistaken for a value */
.st-key-f_number input { font-size: 1.4rem; letter-spacing: .3rem; font-weight: 600; color: #1E1B4B; }
.st-key-f_number input::placeholder { font-size: .95rem; letter-spacing: normal; font-weight: 400;
  color: #A3A8C3; opacity: 1; }
/* ประเภท box: glows while it has focus, and the save button gets a ring
   because Enter there saves */
.st-key-f_kind { border-radius: .75rem; padding: .25rem .5rem; margin: 0 -.5rem; transition: background .15s; }
.st-key-f_kind label:has(input:disabled) { opacity: .35; cursor: not-allowed; }
.st-key-f_kind:focus-within { background: #EEF0FA; box-shadow: inset 0 0 0 2px #A5B4FC; }
.st-key-card_entry:has(.st-key-f_kind :focus) .st-key-save_btn button { outline: 3px solid #FBBF24; outline-offset: 3px; }

/* Clear ring when Enter has moved focus onto a save button */
.st-key-save_btn button:focus-visible, .st-key-th_save button:focus-visible, button.lc-focus {
  outline: 3px solid #FBBF24; outline-offset: 3px; }

/* ---- login */
.st-key-login_card { max-width: 420px; margin: 8vh auto 0; background: #fff;
  box-shadow: 0 10px 30px rgba(79, 70, 229, .12); }

/* Hide the 🔗 "copy link" icon Streamlit puts next to every heading
   (the headings keep their ids, so the navbar still jumps to them) */
[data-testid="stHeaderActionElements"] { display: none; }

/* Hide Streamlit's small "Press Enter to apply / submit form" hints */
[data-testid="InputInstructions"] { display: none; }

/* Script holder takes no space */
.st-key-js_hook { display: none; }
"""

JS = r"""
<script>
(() => {
  if (window.__lcQoL) return;            // Streamlit re-sends this on every rerun; set up once
  window.__lcQoL = true;
  const doc = document;
  const field = (key, sel = "input") => doc.querySelector(`.st-key-${key} ${sel}`);
  const NUMBER_INPUTS = '.st-key-f_number input, [class*="st-key-e_number_"] input';
  // Enter moves box to box. On the last box: `enterSaves` clicks save straight away,
  // otherwise focus moves onto the save button and Enter there saves.
  // `back` is where the cursor goes after saving (null = stay).
  const FLOWS = __FLOWS__;
  // Focus a box; for a choice (radio) box, focus the option that is selected
  const focusField = (key) => {
    const el = field(key, "input:checked") || field(key);
    if (!el) return;
    el.focus();
    if (el.select && el.type !== "radio") el.select();
  };
  const saveNow = (flow) => {
    const save = field(flow.button, "button");
    if (save) save.click();
    if (flow.back) setTimeout(() => focusField(flow.back), 700);
  };

  // ประเภท box: keys 1 / 2 / 3 pick the 1st / 2nd / 3rd option
  doc.addEventListener("keydown", (e) => {
    if (!/^[1-9]$/.test(e.key) || !e.target.closest || !e.target.closest(".st-key-f_kind")) return;
    const options = doc.querySelectorAll(".st-key-f_kind input[type=radio]");
    const pick = options[Number(e.key) - 1];
    e.preventDefault();
    if (!pick || pick.disabled) return;
    pick.click();
    setTimeout(() => { const el = field("f_kind", "input:checked"); if (el) el.focus(); }, 150);
  }, true);

  doc.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.isComposing || !e.target.closest) return;
    for (const flow of FLOWS) {
      if (e.target.closest(`.st-key-${flow.button}`)) {   // the browser clicks the button itself
        e.target.classList.remove("lc-focus");
        if (flow.back) setTimeout(() => { const n = field(flow.back); if (n) n.focus(); }, 600);
        return;
      }
      const i = flow.fields.findIndex((k) => e.target.closest(`.st-key-${k}`));
      if (i < 0) continue;
      // Wait a moment so Streamlit first stores what was typed
      setTimeout(() => {
        if (i < flow.fields.length - 1) {
          focusField(flow.fields[i + 1]);
        } else if (flow.enterSaves) {
          saveNow(flow);
        } else {
          const save = field(flow.button, "button");
          if (save) { save.focus(); save.classList.add("lc-focus"); }
        }
      }, 80);
      return;
    }
  }, true);

  // Number boxes accept digits only: block anything else as it is typed or pasted
  const isNumberBox = (el) => el && el.matches && el.matches(NUMBER_INPUTS);
  doc.addEventListener("beforeinput", (e) => {
    if (isNumberBox(e.target) && e.data && /\D/.test(e.data)) e.preventDefault();
  }, true);
  doc.addEventListener("paste", (e) => {
    const text = (e.clipboardData || window.clipboardData)?.getData("text") || "";
    if (isNumberBox(e.target) && /\D/.test(text)) e.preventDefault();
  }, true);
  // Safety net for keyboards that skip beforeinput (some phones): strip non-digits
  const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  doc.addEventListener("input", (e) => {
    const el = e.target;
    if (!isNumberBox(el) || !/\D/.test(el.value)) return;
    setValue.call(el, el.value.replace(/\D/g, ""));
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }, true);

  // Phones: show the number keypad, and a "next" key instead of "return"
  const decorate = () => {
    doc.querySelectorAll(NUMBER_INPUTS).forEach((el) => {
      el.setAttribute("inputmode", "numeric");
      el.setAttribute("autocomplete", "off");
    });
    // 2-digit number: switch off the 3rd option (โต๊ด). A disabled option can't be
    // clicked and the arrow keys skip it.
    const tod = doc.querySelectorAll(".st-key-f_kind input[type=radio]")[2];
    const noTod = !!doc.querySelector(".st-key-no_tod_flag");
    if (tod && tod.disabled !== noTod) tod.disabled = noTod;
    const hints = { f_buyer: "next", f_number: "next", f_amount: "next" };
    for (const [k, v] of Object.entries(hints)) { const el = field(k); if (el) el.setAttribute("enterkeyhint", v); }
  };
  new MutationObserver(decorate).observe(doc.body, { childList: true, subtree: true });
  decorate();
})();
</script>
"""


def inject_styles() -> None:
    st.html(f"<style>{CSS}</style>")


def inject_keyboard_script(threshold_count: int) -> None:
    flows = [
        {"fields": ["f_buyer", "f_number", "f_amount", "f_kind"], "button": "save_btn", "back": "f_number", "enterSaves": True},
        {"fields": [f"th_{i}" for i in range(threshold_count)], "button": "th_save", "back": None, "enterSaves": False},
    ]
    with st.container(key="js_hook"):
        st.html(JS.replace("__FLOWS__", json.dumps(flows)), unsafe_allow_javascript=True)


def hero(subtitle: str, stats: list[tuple[str, str, bool]], archived: bool = False) -> None:
    """Banner with the app name, which งวด is shown, and a row of (value, label, highlight) chips.
    `archived` turns it grey for an old งวด."""
    chips = "".join(
        f'<div class="lc-stat{" hot" if hot else ""}"><b>{value}</b><span>{label}</span></div>'
        for value, label, hot in stats
    )
    st.html(
        f'<div class="lc-hero{" archived" if archived else ""}"><h1>📝 Lottery Checker</h1>'
        f'<div class="sub">{html.escape(subtitle)}</div>'
        f'<div class="lc-stats">{chips}</div></div>'
    )


def navbar(over_count: int, has_entry: bool = True) -> None:
    links = []
    for anchor, label in SECTIONS:
        if anchor == "entry" and not has_entry:
            continue
        badge = f'<span class="badge">{over_count}</span>' if anchor == "over" and over_count else ""
        links.append(f'<a href="#{anchor}" target="_self">{label}{badge}</a>')
    live = '<span class="live"><i></i>อัปเดตอัตโนมัติ</span>'
    with st.container(key="navbar"):
        st.html(f'<nav class="lc-nav">{"".join(links)}{live}</nav>')
