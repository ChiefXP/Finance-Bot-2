import csv, os, re, shelve, requests
from bs4 import BeautifulSoup
from groq import Groq
import streamlit as st

# --- 1. CONFIG, SECRETS, AND CONSTANTS ---
st.set_page_config(page_title="ishowfinance", layout="wide")
st.title("ishowfinance")
DB_FILE, CSV_FILE, TXT_FILE = "finance_db", "finance_records.csv", "finance_notes.txt"
URLS = [  # Permitted public reference URLs for scraping practice
    "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "https://www.sec.gov/edgar/search/",
    "https://www.sec.gov/search-filings",
    "https://en.wikipedia.org/wiki/MarketWatch",
    "https://market.watch/",
]
RESPONSES = {  # Case-insensitive rule-based replies and easter eggs
    "hello": "Hello! How can I assist you?", "hi": "Hi there!",
    "bye": "Goodbye! Have a great day!", "goodbye": "Goodbye! Have a good day!",
    "how are you?": "I'm here to help you with your finance questions!",
    "what is a budget?": "A budget is a plan for tracking your income, savings, and expenses.",
    "can you show me finance?": "Always.",
    "what else can you do?": "I am programmed to answer questions exclusively about finance.",
}
# Regex 1: extracts dollar values or percentages; Regex 2: validates 1-5 letter stock tickers
MONEY_OR_PCT_RE = re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?|\d+(?:\.\d+)?%")
TICKER_RE = re.compile(r"^[A-Z]{1,5}$")
groq_key = st.secrets.get("GROQ_API_KEY")  # Safe lookup so missing secrets don't crash startup
client = Groq(api_key=groq_key) if groq_key else None

# --- 2. SCRAPING, REGEX, SHELVE CRUD, AND FILE HELPERS ---
def scrape_finance(url: str, n: int = 5) -> list[dict]:
    """Fetches HTML with timeout/status checks and extracts at least n table/text records."""
    try:
        r = requests.get(url, headers={"User-Agent": "IT140FinanceBot/1.0 (student@example.edu)"}, timeout=10)
        r.raise_for_status()
        rows = BeautifulSoup(r.text, "html.parser").select("table tr")
        out = []
        for tr in rows[1:]:  # Loops over table rows to collect structured records
            cols = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"]) if c.get_text(strip=True)]
            if len(cols) >= 2:
                info = " | ".join(cols[1:4])
                out.append({"title": cols[0][:60], "info": info[:120], "tags": MONEY_OR_PCT_RE.findall(info), "src": url})
            if len(out) >= n: break
        return out
    except Exception as e:
        st.error(f"Scrape error: {e}"); return []

def crud_op(action: str, key: str = "", val: dict | None = None):
    """Performs Create, Read, Update, Delete, and Read-All on a persistent shelve database."""
    with shelve.open(DB_FILE) as db:
        if action == "create" and key and val: db[key] = val
        elif action == "read_all": return dict(db)
        elif action == "update" and key and val and key in db:
            cur = db[key]; cur.update(val); db[key] = cur
        elif action == "delete" and key in db: del db[key]
    return {}

def export_csv(records: dict, path: str = CSV_FILE) -> str:
    """Writes stored shelve records to CSV using a context manager."""
    try:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["key", "title", "info"])
            for k, v in records.items(): w.writerow([k, v.get("title", ""), v.get("info", "")])
        return f"Exported {len(records)} records to {path}."
    except Exception as e: return f"CSV error: {e}"

def read_file_safe(path: str) -> str:
    """Checks file existence first and reads text safely with 'with open()'."""
    if not os.path.exists(path): return f"File '{path}' does not exist."
    try:
        with open(path, "r", encoding="utf-8") as f: return f.read()
    except Exception as e: return f"Read error: {e}"

def bot_reply(prompt: str, saved: dict, scraped: list[dict]) -> str:
    """Checks rule-based dictionary first, then queries Groq with scraped/saved finance context."""
    low = prompt.strip().lower()
    if low in RESPONSES: return RESPONSES[low]
    if not client: return "Add GROQ_API_KEY to .streamlit/secrets.toml for AI answers."
    ctx = f"Saved: {list(saved.items())[:5]} | Scraped: {scraped[:5]}"  # Supplies collected data to AI
    try:
        res = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {"role": "system", "content": f"You are ishowfinance, a blunt personal finance bot. Use this data when relevant: {ctx}"},
                {"role": "user", "content": prompt},
            ],
        )
        return res.choices[0].message.content
    except Exception as e: return f"AI error: {e}"  # Captures exception cleanly into 'e'

# --- 3. STREAMLIT STATE AND SINGLE-APP UI TABS ---
st.session_state.setdefault("messages", [])
st.session_state.setdefault("scraped", [])
tab1, tab2, tab3, tab4 = st.tabs(["Chat", "Scrape & Regex", "Shelve CRUD", "Files"])

with tab1:  # Chat UI: renders history, handles input, and appends rule-based or AI responses
    for m in st.session_state.messages:
        with st.chat_message(m["role"]): st.markdown(m["content"])
    if q := st.chat_input("Ask ishowfinance a question here......"):
        st.session_state.messages.append({"role": "user", "content": q})
        with st.chat_message("user"): st.markdown(q)
        ans = bot_reply(q, crud_op("read_all"), st.session_state.scraped)
        st.session_state.messages.append({"role": "assistant", "content": ans})
        with st.chat_message("assistant"): st.markdown(ans)

with tab2:  # Scraper & Regex UI: fetches 5+ items, validates tickers, and saves items to shelve
    u = st.selectbox("Target URL", URLS)
    if st.button("Scrape 5 Records"): st.session_state.scraped = scrape_finance(u, 5)
    for i, item in enumerate(st.session_state.scraped):
        st.write(f"**{item['title']}** — {item['info']} | Matches: {item['tags']}")
        if st.button("Save to Shelve", key=f"s_{i}"):
            crud_op("create", f"{item['title'][:20]}_{i}", item); st.success("Saved.")
    tkr = st.text_input("Validate Ticker (1-5 uppercase letters)")
    if tkr: st.write("Valid ticker" if TICKER_RE.match(tkr.strip().upper()) else "Invalid ticker")

with tab3:  # Shelve CRUD UI: lists all persisted records and supports Create, Update, and Delete
    recs = crud_op("read_all"); st.json(recs)
    k = st.text_input("Record Key"); title = st.text_input("Title"); info = st.text_input("Details")
    c1, c2, c3 = st.columns(3)
    if c1.button("Create/Save") and k: crud_op("create", k, {"title": title, "info": info}); st.rerun()
    if c2.button("Update") and k: crud_op("update", k, {"title": title, "info": info}); st.rerun()
    if c3.button("Delete") and k: crud_op("delete", k); st.rerun()

with tab4:  # File Handling UI: exports CSV, writes notes to TXT, and reads existing files safely
    if st.button("Export Shelve to CSV"): st.info(export_csv(crud_op("read_all")))
    note = st.text_area("Write TXT Note")
    if st.button("Save TXT") and note:
        with open(TXT_FILE, "w", encoding="utf-8") as f: f.write(note)
        st.success(f"Saved {TXT_FILE}")
    fpath = st.selectbox("Read File", [CSV_FILE, TXT_FILE])
    if st.button("Read Selected File"): st.text(read_file_safe(fpath))
