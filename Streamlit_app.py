import csv
import os
import re
import shelve
import requests
import streamlit as st
from bs4 import BeautifulSoup
from groq import Groq

URLS = {"S&P 500": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"}
DB_FILE = "finance_db"
CSV_FILE = "finance_records.csv"

TICKER_RE = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
RULES = {"hello": "Hello! Ask me about stocks or budgets.", "what is a budget?": "A budget tracks income and expenses."}

api_key = st.secrets.get("GROQ_API_KEY")
client = Groq(api_key=api_key) if api_key else None


def crud_db(op, key="", value=None):
    with shelve.open(DB_FILE) as db:
        if op == "create" and key:
            db[key] = value
        elif op == "read":
            return dict(db)
        elif op == "update" and key in db:
            item = db[key]
            item.update(value)
            db[key] = item
        elif op == "delete" and key in db:
            del db[key]
    return {}


def scrape_stocks(source):
    try:
        r = requests.get(URLS[source], headers={"User-Agent": "IT140Bot/1.0"}, timeout=10)
        r.raise_for_status()
        table = BeautifulSoup(r.text, "html.parser").find("table", id="constituents") or BeautifulSoup(r.text, "html.parser").find("table", class_="wikitable")
        rows = []
        for tr in table.find_all("tr")[1:6]:
            cells = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
            if len(cells) >= 2:
                ticker = next((c for c in cells if TICKER_RE.match(c)), cells[0])
                details = " | ".join(c for c in cells if c != ticker)[:100]
                rows.append({"ticker": ticker, "details": details, "nums": NUMBER_RE.findall(details), "source": source})
        return rows, None
    except Exception as e:
        return [], f"Scrape error: {e}"


def ask_bot(prompt, saved, scraped):
    low = prompt.strip().lower()
    if low in RULES:
        return RULES[low]
    if not client:
        return "Missing GROQ_API_KEY in secrets."
    try:
        res = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {"role": "system", "content": f"Finance assistant. Saved: {list(saved.values())[:3]} Scraped: {scraped[:3]}"},
                {"role": "user", "content": prompt},
            ],
        )
        return res.choices[0].message.content
    except Exception as e:
        return f"AI error: {e}"


st.title("ishowspeed 2.0")
st.session_state.setdefault("messages", [])
st.session_state.setdefault("scraped", [])
t1, t2, t3, t4 = st.tabs(["Chat", "Stocks", "Database", "CSV"])

with t1:
    for m in st.session_state.messages:
        st.chat_message(m["role"]).write(m["content"])

with t2:
    src = st.selectbox("Source", list(URLS.keys()))
    if st.button("Scrape"):
        st.session_state.scraped, err = scrape_stocks(src)
        if err:
            st.error(err)
    for item in st.session_state.scraped:
        st.write(item)
    pick = st.multiselect("Save tickers", [s["ticker"] for s in st.session_state.scraped])
    if st.button("Save"):
        for s in st.session_state.scraped:
            if s["ticker"] in pick:
                crud_db("create", s["ticker"], s)

with t3:
    st.json(crud_db("read"))
    k = st.text_input("Ticker").strip().upper()
    d = st.text_input("Details")
    if st.button("Create") and k:
        crud_db("create", k, {"ticker": k, "details": d, "source": "Manual"})
    if st.button("Update") and k:
        crud_db("update", k, {"details": d})
    if st.button("Delete") and k:
        crud_db("delete", k)

with t4:
    if st.button("Export CSV"):
        with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["ticker", "details", "source"])
            for v in crud_db("read").values():
                w.writerow([v.get("ticker", ""), v.get("details", ""), v.get("source", "")])
        st.success("Exported.")
    if st.button("Read CSV"):
        if os.path.exists(CSV_FILE):
            with open(CSV_FILE, "r", encoding="utf-8") as f:
                st.text(f.read())
        else:
            st.warning("No CSV file yet.")

if prompt := st.chat_input("Ask a finance question..."):
    ans = ask_bot(prompt, crud_db("read"), st.session_state.scraped)
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.messages.append({"role": "assistant", "content": ans})
    st.rerun()
