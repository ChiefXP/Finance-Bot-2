import csv, os, re, shelve, requests
import streamlit as st
from bs4 import BeautifulSoup
from groq import Groq

URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
DB, CSV = "finance_db", "finance_records.csv"
RULES = {"hello": "Hello! How can I assist you?", "what is a budget?": "A budget tracks income, savings, and expenses."}
TICKER = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")  # regex 1: validate a ticker
YEAR = re.compile(r"\d{4}")                      # regex 2: extract a year

try:
    client = Groq(api_key=st.secrets["GROQ_API_KEY"])
except Exception:
    client = None

def scrape():
    """Returns a tuple: (list of 10 records, error message or None)."""
    try:
        r = requests.get(URL, headers={"User-Agent": "IT140Bot/1.0"}, timeout=10)
        r.raise_for_status()
        rows = BeautifulSoup(r.text, "html.parser").find("table", id="constituents").find_all("tr")[1:11]
        records = []
        for row in rows:
            c = [td.get_text(strip=True) for td in row.find_all("td")]
            records.append({"ticker": c[0], "company": c[1], "sector": c[2], "founded": (YEAR.findall(c[7]) or ["N/A"])[0]})
        return records, None
    except Exception as e:
        return [], f"Scrape error: {e}"

def save(key, rec):
    with shelve.open(DB) as db:
        db[key] = rec

def load():
    with shelve.open(DB) as db:
        return dict(db)

def update(key, changes):
    with shelve.open(DB) as db:
        if key in db:
            rec = db[key]
            rec.update(changes)
            db[key] = rec

def remove(key):
    with shelve.open(DB) as db:
        if key in db:
            del db[key]

def reply(q, saved, scraped):
    if q.strip().lower() in RULES:
        return RULES[q.strip().lower()]
    if not client:
        return "Missing GROQ_API_KEY in secrets."
    try:
        r = client.chat.completions.create(model="openai/gpt-oss-20b", messages=[
            {"role": "system", "content": f"Blunt finance bot. Saved: {list(saved.values())[:10]} Scraped: {scraped[:10]}"},
            {"role": "user", "content": q}])
        return r.choices[0].message.content
    except Exception as e:
        return f"AI error: {e}"

st.title("ishowfinance")
st.session_state.setdefault("msgs", [])
st.session_state.setdefault("scraped", [])
chat_tab, scrape_tab, db_tab, csv_tab = st.tabs(["Chat", "Scrape", "Database", "CSV"])

with chat_tab:
    for m in st.session_state.msgs:
        st.write(f"{m['role']}: {m['content']}")

with scrape_tab:
    if st.button("Scrape / Refresh"):
        st.session_state.scraped, err = scrape()
        if err:
            st.error(err)
    for i, rec in enumerate(st.session_state.scraped):
        st.write(rec, "Valid ticker:", bool(TICKER.match(rec["ticker"])))
        if st.button("Save", key=i):
            save(rec["ticker"], rec)

with db_tab:
    key = st.text_input("Ticker").upper()
    company = st.text_input("Company")
    if st.button("Create") and TICKER.match(key):
        save(key, {"ticker": key, "company": company})
    if st.button("Update"):
        update(key, {"company": company})
    if st.button("Delete"):
        remove(key)
    st.json(load())

with csv_tab:
    if st.button("Export CSV"):
        with open(CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["ticker", "company"])
            for k, r in load().items():
                w.writerow([k, r["company"]])
    if st.button("Read CSV"):
        if os.path.exists(CSV):
            with open(CSV, encoding="utf-8") as f:
                st.text(f.read())
        else:
            st.text("CSV not found.")

if q := st.chat_input("Ask ishowfinance..."):
    st.session_state.msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": reply(q, load(), st.session_state.scraped)}]
    st.rerun()
