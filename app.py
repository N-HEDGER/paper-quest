import math
import streamlit as st
import streamlit.components.v1 as components
import base64
import requests
import yaml
from pathlib import Path

BASE = Path(__file__).parent
WEEKS_DIR = BASE / "weeks"
CONFIG_FILE = BASE / "config.yaml"
HERO_IMAGE = BASE / "graphics" / "A97603_SREP_TOP_100_NEUROSCI_HERO_580x326px-b834fe7c2c0f7a2082d6501e2a5b8433.jpg"

WEEK_NUMBERS = []


def _load_config():
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as fh:
            return yaml.safe_load(fh) or {}
    return {}


APP_CONFIG = _load_config()
MAX_WEEK = APP_CONFIG.get("max_week")


def _load_weeks():
    weeks = []
    for f in sorted(WEEKS_DIR.glob("week_*.yaml")):
        with open(f) as fh:
            w = yaml.safe_load(fh)
            weeks.append(w)
            WEEK_NUMBERS.append(w["week_number"])
    return weeks


WEEKS = _load_weeks()


# ---------------------------------------------------------------------------
# Google Sheets persistence
# ---------------------------------------------------------------------------

def _get_gsheet():
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError:
        return None

    try:
        creds_dict = dict(st.secrets["gcp_service_account"])
    except (KeyError, FileNotFoundError):
        return None

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)

    try:
        sheet_url = st.secrets["sheet_url"]
        spreadsheet = client.open_by_url(sheet_url)
    except (KeyError, FileNotFoundError):
        return None

    return spreadsheet.sheet1


def _load_user_progress(username: str):
    sheet = _get_gsheet()
    if sheet is None:
        return None

    try:
        records = sheet.get_all_records()
    except Exception:
        return None

    for row in records:
        if str(row.get("username", "")).strip().lower() == username.strip().lower():
            return row
    return {}


def _save_user_progress(username: str):
    sheet = _get_gsheet()
    if sheet is None:
        return

    progress = {}
    for wn in WEEK_NUMBERS:
        col = f"week_{wn}"
        progress[col] = st.session_state.get(f"week_{wn}_stage", 0)
    progress["xp"] = st.session_state.get("xp", 0)

    try:
        cell = sheet.find(username, in_column=1)
        row_num = cell.row
    except Exception:
        cell = None
        row_num = None

    headers = [f"week_{wn}" for wn in WEEK_NUMBERS]
    all_headers = ["username"] + headers + ["xp"]

    if row_num is None:
        existing_headers = sheet.row_values(1)
        if not existing_headers or existing_headers[0] != "username":
            sheet.update("A1", [all_headers])
        values = [username] + [progress.get(h, 0) for h in headers] + [progress["xp"]]
        sheet.append_row(values)
    else:
        existing_headers = sheet.row_values(1)
        if not existing_headers or existing_headers[0] != "username":
            sheet.update("A1", [all_headers])
            existing_headers = all_headers
        values = [username] + [progress.get(h, 0) for h in headers] + [progress["xp"]]
        sheet.update(f"A{row_num}", [values])


def _save_paper_feedback(username: str, week_number: int, paper_index: int,
                         difficulty: int, feedback_text: str):
    sheet = _get_gsheet()
    if sheet is None:
        return

    try:
        spreadsheet = sheet.spreadsheet
        try:
            fb_sheet = spreadsheet.worksheet("Feedback")
        except Exception:
            fb_sheet = spreadsheet.add_worksheet(title="Feedback", rows=500, cols=5)
            fb_sheet.update("A1", [["username", "week", "paper", "difficulty", "feedback"]])

        fb_sheet.append_row([username, week_number, paper_index + 1, difficulty, feedback_text])
    except Exception:
        pass


def _restore_progress_to_session(username: str, row: dict):
    st.session_state.username = username
    st.session_state.logged_in = True
    st.session_state.xp = int(row.get("xp", 0))
    for wn in WEEK_NUMBERS:
        col = f"week_{wn}"
        st.session_state[f"week_{wn}_stage"] = int(row.get(col, 0))


def _week_is_unlocked(week_idx: int) -> bool:
    wn = WEEK_NUMBERS[week_idx]
    if MAX_WEEK is not None and wn > MAX_WEEK:
        return False
    return True


def _sheets_available() -> bool:
    try:
        import gspread  # noqa: F401
        from google.oauth2.service_account import Credentials  # noqa: F401
        _ = st.secrets["gcp_service_account"]
        _ = st.secrets["sheet_url"]
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Styling
# ---------------------------------------------------------------------------

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

.stApp { font-family: 'Inter', sans-serif; }

section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #1c1e22 0%, #22252a 50%, #1a1c20 100%);
    border-right: 1px solid rgba(212, 160, 84, 0.12);
}
section[data-testid="stSidebar"] .stMarkdown p,
section[data-testid="stSidebar"] .stMarkdown h2,
section[data-testid="stSidebar"] .stMarkdown h3 {
    color: #dcd5cb !important;
}

.hero-banner {
    position: relative; border-radius: 16px; overflow: hidden;
    margin-bottom: 2rem; box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
}
.hero-banner img { width: 100%; height: 200px; object-fit: cover; display: block; }
.hero-overlay {
    position: absolute; bottom: 0; left: 0; right: 0;
    padding: 1.5rem 2rem;
    background: linear-gradient(transparent, rgba(28, 30, 34, 0.95));
}
.hero-overlay h1 {
    font-size: 1.8rem; font-weight: 700; color: #ffffff;
    margin: 0 0 0.25rem 0; text-shadow: 0 2px 8px rgba(0,0,0,0.5);
}
.hero-overlay p {
    font-size: 0.95rem; color: rgba(220, 213, 203, 0.85);
    margin: 0; font-weight: 300;
}

.content-card {
    background: linear-gradient(135deg, rgba(36, 38, 43, 0.8) 0%, rgba(30, 32, 36, 0.6) 100%);
    border: 1px solid rgba(212, 160, 84, 0.1); border-radius: 12px;
    padding: 2rem; margin-bottom: 1.5rem; backdrop-filter: blur(10px);
}
.question-card {
    background: rgba(28, 30, 34, 0.6);
    border: 1px solid rgba(212, 160, 84, 0.08); border-radius: 10px;
    padding: 1.5rem; margin-bottom: 1.2rem;
}

.stage-pill {
    display: inline-flex; align-items: center; gap: 0.5rem;
    padding: 0.4rem 1rem; border-radius: 20px; font-size: 0.85rem;
    font-weight: 500; margin-bottom: 0.4rem; width: 100%;
}
.stage-done {
    background: rgba(80, 200, 120, 0.12); color: #50c878;
    border: 1px solid rgba(80, 200, 120, 0.2);
}
.stage-active {
    background: rgba(212, 160, 84, 0.18); color: #e0b86a;
    border: 1px solid rgba(212, 160, 84, 0.35);
    box-shadow: 0 0 12px rgba(212, 160, 84, 0.12);
}
.stage-locked {
    background: rgba(60, 58, 55, 0.3); color: rgba(160, 155, 145, 0.45);
    border: 1px solid rgba(100, 95, 85, 0.15);
}

.xp-display {
    text-align: center; padding: 1.2rem; margin-top: 1rem;
    background: linear-gradient(135deg, rgba(212, 160, 84, 0.08) 0%, rgba(212, 160, 84, 0.04) 100%);
    border: 1px solid rgba(212, 160, 84, 0.15); border-radius: 12px;
}
.xp-number { font-size: 2.5rem; font-weight: 700; color: #d4a054; line-height: 1; }
.xp-label {
    font-size: 0.75rem; font-weight: 600; color: rgba(212, 160, 84, 0.6);
    text-transform: uppercase; letter-spacing: 0.1em;
}

.section-header { display: flex; align-items: center; gap: 0.75rem; margin-bottom: 1.5rem; }
.section-icon {
    font-size: 2rem; width: 3rem; height: 3rem;
    display: flex; align-items: center; justify-content: center;
    border-radius: 10px; background: rgba(212, 160, 84, 0.1);
}
.section-title { font-size: 1.4rem; font-weight: 600; color: #dcd5cb; margin: 0; }
.section-subtitle { font-size: 0.85rem; color: rgba(197, 192, 184, 0.6); margin: 0; }

.paper-meta { display: flex; gap: 1rem; margin: 0.75rem 0 1.5rem 0; flex-wrap: wrap; }
.meta-tag {
    font-size: 0.78rem; padding: 0.3rem 0.75rem; border-radius: 6px;
    background: rgba(212, 160, 84, 0.08); color: rgba(220, 213, 203, 0.75);
    border: 1px solid rgba(212, 160, 84, 0.12);
}

.completion-card {
    text-align: center;
    background: linear-gradient(135deg, rgba(80, 200, 120, 0.06) 0%, rgba(212, 160, 84, 0.06) 100%);
    border: 1px solid rgba(80, 200, 120, 0.18); border-radius: 16px; padding: 3rem 2rem;
}
.completion-icon { font-size: 4rem; margin-bottom: 1rem; }

.stProgress > div > div {
    background: linear-gradient(90deg, #b8842e, #d4a054) !important; border-radius: 10px;
}
.stProgress > div { background: rgba(212, 160, 84, 0.1) !important; border-radius: 10px; }

.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #b8842e 0%, #d4a054 100%) !important;
    border: none !important; border-radius: 8px !important; font-weight: 600 !important;
    padding: 0.6rem 1.5rem !important; transition: all 0.2s ease !important;
    box-shadow: 0 4px 15px rgba(212, 160, 84, 0.2) !important;
    color: #fff !important;
}
.stButton > button[kind="primary"]:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 20px rgba(212, 160, 84, 0.3) !important;
}
.stButton > button[kind="secondary"] {
    border: 1px solid rgba(212, 160, 84, 0.25) !important; border-radius: 8px !important;
    font-weight: 500 !important; color: #d4a054 !important;
}

.stRadio > div { gap: 0.3rem !important; }

.stTextArea textarea {
    border: 1px solid rgba(212, 160, 84, 0.15) !important; border-radius: 8px !important;
    background: rgba(28, 30, 34, 0.6) !important;
}
.stTextArea textarea:focus {
    border-color: rgba(212, 160, 84, 0.4) !important;
    box-shadow: 0 0 0 2px rgba(212, 160, 84, 0.08) !important;
}

.sidebar-brand {
    text-align: center; padding: 0.5rem 0 1.5rem 0;
    border-bottom: 1px solid rgba(212, 160, 84, 0.12); margin-bottom: 1.5rem;
}
.sidebar-brand h2 {
    font-size: 1.3rem; font-weight: 700;
    background: linear-gradient(135deg, #d4a054, #e0c08a);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin: 0;
}
.sidebar-brand p {
    font-size: 0.75rem; color: rgba(197, 192, 184, 0.45); margin: 0.25rem 0 0 0;
}

.login-card {
    max-width: 400px; margin: 4rem auto; padding: 2.5rem;
    background: linear-gradient(135deg, rgba(36, 38, 43, 0.9) 0%, rgba(30, 32, 36, 0.7) 100%);
    border: 1px solid rgba(212, 160, 84, 0.15); border-radius: 16px;
    backdrop-filter: blur(10px); text-align: center;
}

.glossary-entry {
    display: flex; flex-direction: column; gap: 0.2rem;
    padding: 0.6rem 0; border-bottom: 1px solid rgba(212, 160, 84, 0.08);
}
.glossary-entry:last-child { border-bottom: none; }
.glossary-term {
    font-weight: 600; font-size: 0.9rem; color: #d4a054;
}
.glossary-def {
    font-size: 0.85rem; color: rgba(197, 192, 184, 0.8); line-height: 1.4;
}
</style>
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _init_state():
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = not _sheets_available()
    if "username" not in st.session_state:
        st.session_state.username = ""
    if "week_idx" not in st.session_state:
        st.session_state.week_idx = 0
    if "stage" not in st.session_state:
        st.session_state.stage = 0
    if "xp" not in st.session_state:
        st.session_state.xp = 0
    if "mcq_answers" not in st.session_state:
        st.session_state.mcq_answers = {}
    if "sa_revealed" not in st.session_state:
        st.session_state.sa_revealed = set()
    if "sa_self_marks" not in st.session_state:
        st.session_state.sa_self_marks = {}
    for wn in WEEK_NUMBERS:
        key = f"week_{wn}_stage"
        if key not in st.session_state:
            st.session_state[key] = 0


def _current_week_stage_key() -> str:
    wn = WEEKS[st.session_state.week_idx]["week_number"]
    return f"week_{wn}_stage"


def _award_xp(amount: int, reason: str):
    key = f"xp_{reason}"
    if key not in st.session_state:
        st.session_state[key] = True
        st.session_state.xp += amount


def _advance_stage(new_stage: int):
    st.session_state.stage = new_stage
    wk_key = _current_week_stage_key()
    if new_stage > st.session_state.get(wk_key, 0):
        st.session_state[wk_key] = new_stage
    if _sheets_available():
        _save_user_progress(st.session_state.username)


def _progress_fraction() -> float:
    return st.session_state.stage / 6


def _img_to_base64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


# ---------------------------------------------------------------------------
# Citation network
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_citation_network(openalex_id: str, max_citing: int = 15, max_refs: int = 10):
    base = "https://api.openalex.org/works"
    headers = {"Accept": "application/json"}

    citing = requests.get(
        base,
        params={
            "filter": f"cites:{openalex_id}",
            "per_page": max_citing,
            "sort": "cited_by_count:desc",
            "select": "id,doi,title,publication_year,authorships,cited_by_count",
        },
        headers=headers, timeout=10,
    ).json().get("results", [])

    center_data = requests.get(
        f"{base}/{openalex_id}",
        params={"select": "id,doi,title,publication_year,authorships,cited_by_count,referenced_works"},
        headers=headers, timeout=10,
    ).json()

    ref_ids = center_data.get("referenced_works", [])[:max_refs]
    refs = []
    if ref_ids:
        id_filter = "|".join(r.split("/")[-1] for r in ref_ids)
        refs = requests.get(
            base,
            params={
                "filter": f"openalex:{id_filter}",
                "per_page": max_refs,
                "select": "id,doi,title,publication_year,authorships,cited_by_count",
            },
            headers=headers, timeout=10,
        ).json().get("results", [])

    return center_data, citing, refs


def _first_author(work: dict) -> str:
    authorships = work.get("authorships", [])
    if authorships:
        return authorships[0].get("author", {}).get("display_name", "Unknown")
    return "Unknown"


def _short_label(work: dict, max_len: int = 25) -> str:
    title = work.get("title", "Untitled") or "Untitled"
    if len(title) > max_len:
        title = title[:max_len - 1] + "…"
    return title


def _doi_url(work: dict) -> str:
    doi = work.get("doi")
    if doi:
        return doi if doi.startswith("http") else f"https://doi.org/{doi}"
    return ""


def _render_citation_network(paper: dict):
    openalex_id = paper.get("openalex_id")
    if not openalex_id:
        st.info("No citation data available for this paper.")
        return

    with st.spinner("Fetching citation network from OpenAlex..."):
        try:
            center, citing, refs = _fetch_citation_network(openalex_id)
        except Exception:
            st.error("Could not fetch citation data. Please try again later.")
            return

    vis_nodes = []
    vis_edges = []
    node_lookup = {}
    cx, cy, radius = 350, 250, 180

    node_lookup[openalex_id] = center
    vis_nodes.append({
        "id": openalex_id, "label": _short_label(center),
        "title": center.get("title", ""), "size": 35, "color": "#a855f7",
        "font": {"color": "#e0e4ff", "size": 11, "strokeWidth": 3, "strokeColor": "#0a0e27"},
        "shape": "dot", "x": cx, "y": cy,
    })

    n_citing = len(citing)
    for i, work in enumerate(citing):
        wid = work["id"].split("/")[-1]
        node_lookup[wid] = work
        angle = math.pi + (math.pi / (n_citing + 1)) * (i + 1)
        vis_nodes.append({
            "id": wid, "label": _short_label(work), "title": work.get("title", ""),
            "size": 20, "color": "#6482ff",
            "font": {"color": "#8fa4ff", "size": 9, "strokeWidth": 2, "strokeColor": "#0a0e27"},
            "shape": "dot",
            "x": int(cx + radius * math.cos(angle)), "y": int(cy + radius * math.sin(angle)),
        })
        vis_edges.append({"from": wid, "to": openalex_id, "color": {"color": "rgba(100,130,255,0.4)"}, "width": 1.5, "arrows": "to"})

    ref_idx = 0
    n_refs = len(refs)
    for work in refs:
        wid = work["id"].split("/")[-1]
        node_lookup[wid] = work
        if not any(n["id"] == wid for n in vis_nodes):
            angle = (math.pi / (n_refs + 1)) * (ref_idx + 1)
            vis_nodes.append({
                "id": wid, "label": _short_label(work), "title": work.get("title", ""),
                "size": 20, "color": "#50c878",
                "font": {"color": "#50c878", "size": 9, "strokeWidth": 2, "strokeColor": "#0a0e27"},
                "shape": "dot",
                "x": int(cx + radius * math.cos(angle)), "y": int(cy + radius * math.sin(angle)),
            })
            ref_idx += 1
        vis_edges.append({"from": openalex_id, "to": wid, "color": {"color": "rgba(80,200,120,0.4)"}, "width": 1.5, "arrows": "to"})

    st.markdown(
        '<p style="font-size:0.8rem; color:rgba(180,190,220,0.6);">'
        '<span style="color:#a855f7;">●</span> This paper &nbsp; '
        '<span style="color:#6482ff;">●</span> Cited by &nbsp; '
        '<span style="color:#50c878;">●</span> References &nbsp; '
        '<br><span style="font-style:italic; font-size:0.75rem;">Tip: right-click a node and choose "Open in new tab" to view the paper.</span>'
        '</p>',
        unsafe_allow_html=True,
    )

    svg_w, svg_h = 700, 500
    svg_lines = [f'<svg viewBox="0 0 {svg_w} {svg_h}" xmlns="http://www.w3.org/2000/svg" '
                 f'style="width:100%;background:transparent;">']
    for e in vis_edges:
        src = next((n for n in vis_nodes if n["id"] == e["from"]), None)
        tgt = next((n for n in vis_nodes if n["id"] == e["to"]), None)
        if src and tgt:
            svg_lines.append(f'<line x1="{src["x"]}" y1="{src["y"]}" x2="{tgt["x"]}" y2="{tgt["y"]}" '
                             f'stroke="{e["color"]["color"]}" stroke-width="1.5"/>')
    for n in vis_nodes:
        r = n["size"] // 2
        work = node_lookup.get(n["id"], {})
        doi_link = _doi_url(work)
        title_attr = (work.get("title") or "").replace('"', '&quot;').replace("'", "&#39;").replace('<', '&lt;')
        author = _first_author(work)
        year = work.get("publication_year", "")
        tooltip = f"{title_attr}&#10;{author} · {year}" if author else title_attr
        if doi_link:
            svg_lines.append(f'<a href="{doi_link}" target="_blank" rel="noopener">')
        svg_lines.append(f'<circle cx="{n["x"]}" cy="{n["y"]}" r="{r}" fill="{n["color"]}" '
                         f'style="cursor:pointer;" opacity="0.9">'
                         f'<title>{tooltip}</title></circle>')
        label = n["label"]
        font_color = n["font"]["color"]
        svg_lines.append(f'<text x="{n["x"]}" y="{n["y"] + r + 12}" '
                         f'text-anchor="middle" fill="{font_color}" '
                         f'font-size="9" font-family="sans-serif" pointer-events="none">{label}</text>')
        if doi_link:
            svg_lines.append('</a>')
    svg_lines.append('</svg>')
    graph_html = f'''<!DOCTYPE html>
<html><head><style>html,body{{margin:0;padding:0;overflow:hidden;background:transparent;}}</style></head>
<body>{chr(10).join(svg_lines)}</body></html>'''
    components.html(graph_html, height=520)

    def _render_paper_list(works):
        works_sorted = sorted(works, key=lambda w: w.get("cited_by_count", 0), reverse=True)
        for w in works_sorted:
            doi_link = _doi_url(w)
            title = w.get("title", "Untitled") or "Untitled"
            author = _first_author(w)
            year = w.get("publication_year", "—")
            cites = w.get("cited_by_count", 0)
            if doi_link:
                st.markdown(
                    f'<div style="padding:0.5rem 0; border-bottom:1px solid rgba(100,120,255,0.1);">'
                    f'<a href="{doi_link}" target="_blank" style="color:#8fa4ff; text-decoration:none; font-weight:500;">{title}</a>'
                    f'<br><span style="font-size:0.8rem; color:rgba(180,190,220,0.6);">{author} · {year} · {cites} citations</span></div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div style="padding:0.5rem 0; border-bottom:1px solid rgba(100,120,255,0.1);">'
                    f'<span style="color:#e0e4ff; font-weight:500;">{title}</span>'
                    f'<br><span style="font-size:0.8rem; color:rgba(180,190,220,0.6);">{author} · {year} · {cites} citations</span></div>',
                    unsafe_allow_html=True,
                )

    tab_cited, tab_refs = st.tabs(["Cited by", "References"])
    with tab_cited:
        if citing:
            st.caption(f"{len(citing)} papers that cite this work (showing top by citation count)")
            _render_paper_list(citing)
        else:
            st.info("No citing papers found.")
    with tab_refs:
        if refs:
            st.caption(f"{len(refs)} references from this paper")
            _render_paper_list(refs)
        else:
            st.info("No references found.")


# ---------------------------------------------------------------------------
# UI components
# ---------------------------------------------------------------------------

def _render_login():
    if HERO_IMAGE.exists():
        img_b64 = _img_to_base64(HERO_IMAGE)
        st.markdown(
            f'<div class="hero-banner">'
            f'<img src="data:image/jpeg;base64,{img_b64}" alt="banner">'
            f'<div class="hero-overlay"><h1>Paper Quest</h1>'
            f'<p>PY3CNE</p></div></div>',
            unsafe_allow_html=True,
        )

    st.markdown('<div class="login-card">', unsafe_allow_html=True)
    st.markdown("#### Welcome! Enter your username to continue.")
    username = st.text_input("Username", placeholder="e.g. jsmith", label_visibility="collapsed")
    if st.button("Start", type="primary", use_container_width=True):
        if not username or not username.strip():
            st.error("Please enter a username.")
        else:
            username = username.strip()
            row = _load_user_progress(username)
            if row is None:
                st.session_state.username = username
                st.session_state.logged_in = True
                st.rerun()
            elif row == {}:
                _restore_progress_to_session(username, {})
                _save_user_progress(username)
                st.rerun()
            else:
                _restore_progress_to_session(username, row)
                st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)


def _render_hero(week):
    if HERO_IMAGE.exists():
        img_b64 = _img_to_base64(HERO_IMAGE)
        st.markdown(
            f'<div class="hero-banner">'
            f'<img src="data:image/jpeg;base64,{img_b64}" alt="banner">'
            f'<div class="hero-overlay"><h1>Paper Quest</h1>'
            f'<p>{week["subtitle"]}</p></div></div>',
            unsafe_allow_html=True,
        )


def _render_sidebar(week):
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand"><h2>Paper Quest</h2>'
            '<p>PY3CNE</p></div>',
            unsafe_allow_html=True,
        )

        if st.session_state.username:
            st.caption(f"Logged in as **{st.session_state.username}**")
            if st.button("Log out", type="secondary", use_container_width=True):
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()

        if len(WEEKS) > 1:
            week_labels = []
            for i, w in enumerate(WEEKS):
                if _week_is_unlocked(i):
                    week_labels.append(w["title"])
                else:
                    week_labels.append(f"\U0001f512 {w['title']}")

            selected = st.selectbox("Select week", week_labels, index=st.session_state.week_idx)
            new_idx = week_labels.index(selected)
            if selected.startswith("\U0001f512"):
                st.warning("Complete the previous week to unlock this one.")
            elif new_idx != st.session_state.week_idx:
                st.session_state.week_idx = new_idx
                wn = WEEKS[new_idx]["week_number"]
                st.session_state.stage = st.session_state.get(f"week_{wn}_stage", 0)
                st.session_state.mcq_answers = {}
                st.session_state.sa_revealed = set()
                st.session_state.sa_self_marks = {}
                st.rerun()

        st.markdown("#### Journey")
        st.progress(_progress_fraction())

        stage_config = [
            ("Intro Paper 1", "\U0001f3a7"),
            ("Read Paper 1", "\U0001f4d6"),
            ("Paper 1 Questions", "\U0001f4dd"),
            ("Intro Paper 2", "\U0001f3a7"),
            ("Read Paper 2", "\U0001f4d6"),
            ("Paper 2 Questions", "\U0001f4dd"),
            ("Complete", "✅"),
        ]

        for i, (label, icon) in enumerate(stage_config):
            if i < st.session_state.stage:
                css_class, status = "stage-done", "✓"
            elif i == st.session_state.stage:
                css_class, status = "stage-active", "→"
            else:
                css_class, status = "stage-locked", "\U0001f512"
            st.markdown(
                f'<div class="stage-pill {css_class}">{status} {icon} {label}</div>',
                unsafe_allow_html=True,
            )

        st.markdown(
            f'<div class="xp-display">'
            f'<div class="xp-label">Experience Points</div>'
            f'<div class="xp-number">{st.session_state.xp}</div></div>',
            unsafe_allow_html=True,
        )


import re as _re


def _extract_drive_id(url: str) -> str | None:
    m = _re.search(r"/d/([a-zA-Z0-9_-]+)", url)
    return m.group(1) if m else None


def _render_transcript(transcript: str, images: list):
    if not images:
        st.markdown(transcript)
        return
    image_map = {img["after_paragraph"]: img for img in images}
    paragraphs = [p for p in transcript.split("\n\n") if p.strip()]
    for i, para in enumerate(paragraphs):
        st.markdown(para)
        if i in image_map:
            img = image_map[i]
            st.image(img["url"], caption=img.get("caption", ""))


def _render_podcast(week, paper_index: int, next_stage: int):
    paper = week["papers"][paper_index]
    wk = week["week_number"]

    _render_hero(week)

    st.markdown(
        f'<div class="section-header"><div class="section-icon">\U0001f3a7</div>'
        f'<div><p class="section-title">Paper {paper_index + 1} Introduction</p>'
        f'<p class="section-subtitle">{paper["title"]}</p>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        "Listen to a short audio introduction using the play button below. "
        "If you'd prefer to read along, you can expand the transcript underneath the player."
    )

    podcast_url = paper.get("podcast_url", "")

    if podcast_url:
        components.html(
            f'''<div style="position:relative;width:100%;height:160px;overflow:hidden;
                            border-radius:8px;background:#1a1c20;">
              <iframe src="{podcast_url}" width="100%" height="400"
                      allow="autoplay"
                      style="border:none;position:absolute;top:-120px;left:0;
                             width:100%;height:400px;"></iframe>
            </div>''',
            height=168,
        )
    else:
        st.warning("Audio introduction not yet available.")

    transcript = paper.get("podcast_transcript")
    if transcript:
        with st.expander("\U0001f4dc Read the transcript"):
            _render_transcript(transcript, paper.get("podcast_images", []))

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        if st.button("I've listened — continue ▶️", type="primary", use_container_width=True):
            _award_xp(10, f"w{wk}_podcast_p{paper_index}")
            _advance_stage(next_stage)
            st.rerun()


def _render_read_paper(week, paper_index: int, next_stage: int):
    paper = week["papers"][paper_index]
    wk = week["week_number"]

    st.markdown(
        f'<div class="section-header"><div class="section-icon">\U0001f4d6</div>'
        f'<div><p class="section-title">Read Paper {paper_index + 1}</p>'
        f'<p class="section-subtitle">Take your time — the questions come next</p>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        "Read through the paper at your own pace using the embedded viewer below. "
        "A **key terms glossary** is provided underneath to help with unfamiliar terminology. "
        "When you're done reading, you can also explore an interactive **citation network** to see how the paper connects to the wider literature."
    )

    st.markdown(f"**{paper['title']}**")
    st.markdown(
        f'<div class="paper-meta">'
        f'<span class="meta-tag">\U0001f464 {paper["authors"]}</span>'
        f'<span class="meta-tag">\U0001f4f0 {paper.get("journal", "")}</span></div>',
        unsafe_allow_html=True,
    )

    embed_url = paper.get("embed_url")
    if embed_url:
        components.html(
            f'<iframe src="{embed_url}" width="100%" height="800" '
            f'allow="autoplay" style="border:none; border-radius:8px;"></iframe>',
            height=820,
        )
    else:
        st.warning("No embedded viewer available for this paper.")

    glossary = paper.get("glossary", [])
    if glossary:
        with st.expander("\U0001f4d6 Key terms glossary"):
            for entry in glossary:
                st.markdown(
                    f'<div class="glossary-entry">'
                    f'<span class="glossary-term">{entry["term"]}</span>'
                    f'<span class="glossary-def">{entry["definition"]}</span></div>',
                    unsafe_allow_html=True,
                )

    with st.expander("\U0001f52c Explore the citation network"):
        _render_citation_network(paper)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        if st.button("I've read the paper — continue ▶️", type="primary", use_container_width=True):
            _award_xp(10, f"w{wk}_read_p{paper_index}")
            _advance_stage(next_stage)
            st.rerun()


def _render_paper_questions(week, paper_index: int):
    paper = week["papers"][paper_index]
    wk = week["week_number"]

    components.html(
        '<script>window.parent.document.querySelector("section.main").scrollTo(0, 0);</script>',
        height=0,
    )

    st.markdown(
        f'<div class="section-header"><div class="section-icon">\U0001f4dd</div>'
        f'<div><p class="section-title">Paper {paper_index + 1} — Comprehension</p>'
        f'<p class="section-subtitle">{paper["authors"]} · {paper.get("journal", "")}</p>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        "Below you'll find a few multiple-choice questions to check your understanding, "
        "followed by a short-answer section where you can compare your thinking against a model answer. "
        "At the end, you'll be asked to rate how easy you found the paper and flag anything you'd like more detail on."
    )

    st.markdown("#### Multiple Choice")
    mcq_complete = True
    for i, mcq in enumerate(paper.get("mcqs", [])):
        key = f"w{wk}_mcq_p{paper_index}_q{i}"
        st.markdown('<div class="question-card">', unsafe_allow_html=True)
        st.markdown(f"**Q{i+1}.** {mcq['question']}")
        selected = st.radio(
            "Select your answer:", mcq["options"],
            index=None, key=f"radio_{key}", label_visibility="collapsed",
        )
        if selected is not None:
            chosen_idx = mcq["options"].index(selected)
            if chosen_idx == mcq["answer"]:
                st.success("Correct! +5 XP")
                _award_xp(5, key)
                st.session_state.mcq_answers[key] = True
            else:
                st.error("Not quite — try again.")
                st.session_state.mcq_answers[key] = False
        if key not in st.session_state.mcq_answers or not st.session_state.mcq_answers[key]:
            mcq_complete = False
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("#### Short Answer")
    for i, sa in enumerate(paper.get("short_answers", [])):
        sa_key = f"w{wk}_sa_p{paper_index}_q{i}"
        st.markdown('<div class="question-card">', unsafe_allow_html=True)
        st.markdown(f"**Q{i+1}.** {sa['question']}")
        st.text_area("Write your answer here...", key=f"ta_{sa_key}", label_visibility="collapsed", height=120)

        if sa_key not in st.session_state.sa_revealed:
            if st.button("Reveal model answer", key=f"rev_{sa_key}"):
                st.session_state.sa_revealed.add(sa_key)
                _award_xp(10, sa_key)
                st.rerun()
        else:
            st.info(f"**Model answer:** {sa['model_answer']}")
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("#### Paper Feedback")
    st.markdown('<div class="question-card">', unsafe_allow_html=True)
    difficulty_key = f"w{wk}_diff_p{paper_index}"
    difficulty = st.slider(
        "How easy did you find this paper to understand?",
        min_value=1, max_value=5,
        value=st.session_state.get(difficulty_key, 3),
        format="%d",
        help="1 = Very difficult, 5 = Very easy",
        key=f"slider_{difficulty_key}",
    )
    st.session_state[difficulty_key] = difficulty
    st.caption("1 = Very difficult · 2 = Difficult · 3 = Moderate · 4 = Easy · 5 = Very easy")

    feedback_key = f"w{wk}_fb_p{paper_index}"
    feedback_text = st.text_area(
        "Is there anything you found confusing or would like more detail on?",
        key=f"ta_fb_{feedback_key}",
        height=100,
        placeholder="e.g. I didn't fully understand the fMRI methodology...",
    )
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("---")

    all_done = mcq_complete
    if all_done:
        next_stage = st.session_state.stage + 1
        label = "Continue to Paper 2 intro ▶️" if paper_index == 0 else "Complete week \U0001f389"
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            if st.button(label, type="primary", use_container_width=True):
                if _sheets_available():
                    _save_paper_feedback(
                        st.session_state.username, wk, paper_index,
                        difficulty, feedback_text or "",
                    )
                _advance_stage(next_stage)
                st.rerun()
    else:
        st.info("Answer all questions above to continue.")


def _render_complete(week):
    st.balloons()
    _render_hero(week)
    st.markdown(
        f'<div class="completion-card">'
        f'<div class="completion-icon">\U0001f389</div>'
        f'<h2 style="color:#50c878; margin-bottom:0.5rem;">Week Complete!</h2>'
        f'<p style="color:rgba(200,210,255,0.7); font-size:1.1rem;">'
        f'You\'ve finished <strong>{week["title"]}</strong></p>'
        f'<div style="margin-top:1.5rem;">'
        f'<div class="xp-label">Total XP Earned</div>'
        f'<div class="xp-number">{st.session_state.xp}</div></div>'
        f'<p style="color:rgba(180,190,220,0.5); margin-top:1.5rem; font-size:0.9rem;">'
        f'Come back next week for more papers!</p></div>',
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        if st.button("Redo this week 🔄", type="secondary", use_container_width=True):
            wn = week["week_number"]
            st.session_state.stage = 0
            st.session_state[f"week_{wn}_stage"] = 0
            st.session_state.mcq_answers = {}
            st.session_state.sa_revealed = set()
            st.session_state.sa_self_marks = {}
            if _sheets_available():
                _save_user_progress(st.session_state.username)
            st.rerun()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    st.set_page_config(page_title="Paper Quest", page_icon="\U0001f9e0", layout="centered")
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    _init_state()

    if not WEEKS:
        st.error("No week configs found in weeks/ directory.")
        return

    if not st.session_state.logged_in:
        _render_login()
        return

    week_idx = st.session_state.week_idx
    if not _week_is_unlocked(week_idx):
        st.session_state.week_idx = 0
        st.rerun()

    week = WEEKS[week_idx]
    _render_sidebar(week)

    stage = st.session_state.stage
    if stage == 0:
        _render_podcast(week, paper_index=0, next_stage=1)
    elif stage == 1:
        _render_read_paper(week, paper_index=0, next_stage=2)
    elif stage == 2:
        _render_paper_questions(week, paper_index=0)
    elif stage == 3:
        _render_podcast(week, paper_index=1, next_stage=4)
    elif stage == 4:
        _render_read_paper(week, paper_index=1, next_stage=5)
    elif stage == 5:
        _render_paper_questions(week, paper_index=1)
    elif stage >= 6:
        _render_complete(week)


if __name__ == "__main__":
    main()
