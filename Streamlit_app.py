import csv
import io
import os
import re
import shelve
import requests
import streamlit as st
from bs4 import BeautifulSoup
from groq import Groq

URLS = {
    "S&P 500": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "Dow Jones": "https://en.wikipedia.org/wiki/Dow_Jones_Industrial_Average",
    "Nasdaq-100": "https://en.wikipedia.org/wiki/Nasdaq-100",
    "S&P 100": "https://en.wikipedia.org/wiki/S%26P_100",
    "S&P 400": "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies",
}
DB_FILE = "finance_db"
CSV_FILE = "finance_records.csv"

# Regex 1: stock ticker (1-5 uppercase letters, optional .X); Regex 2: numbers/percentages in text
TICKER_PATTERN = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")
STAT_PATTERN = re.compile(r"\b\d+(?:\.\d+)?%?")

# Simple rule-based replies checked before calling Groq
RULE_RESPONSES = {
    "hello": "Hello! Ask me about stocks, budgets, or your saved records.",
    "hi": "Hi there! Ask me about stocks or financial planning.",
    "what is a budget?": "A budget tracks your income, spending, and savings.",
}

api_key = st.secrets.get("GROQ_API_KEY")
client = Groq(api_key=api_key) if api_key else None


def save_stock(ticker, record):
    with shelve.open(DB_FILE) as db:
        db[ticker] = record


def load_stocks():
    with shelve.open(DB_FILE) as db:
        return dict(db)


def update_stock(ticker, new_details):
    with shelve.open(DB_FILE) as db:
        if ticker in db:
            item = db[ticker]
            item["details"] = new_details
            db[ticker] = item
            return True
    return False


def delete_stock(ticker):
    with shelve.open(DB_FILE) as db:
        if ticker in db:
            del db[ticker]
            return True
    return False


def scrape_stocks(source_name):
    url = URLS[source_name]
    try:
        response = requests.get(url, headers={"User-Agent": "IT140Bot/1.0"}, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        table = soup.find("table", id="constituents") or soup.find("table", class_="wikitable")

        records = []
        for row in table.find_all("tr")[1:16]:
            cells = [c.get_text(strip=True) for c in row.find_all(["td", "th"])]
            if len(cells) >= 2:
                ticker = next((c for c in cells if TICKER_PATTERN.match(c)), cells[0])
                details = " | ".join(c for c in cells if c != ticker)[:120]
                stats = STAT_PATTERN.findall(details)
                records.append({
                    "ticker": ticker,
                    "details": details,
                    "stats": stats,
                    "source": source_name,
                })
        return records, None
    except Exception as e:
        return [], f"Scrape error: {e}"


def to_csv(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["ticker", "details", "source"], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def ask_bot(question, saved, scraped):
    cleaned = question.strip().lower()
    if cleaned in RULE_RESPONSES:
        return RULE_RESPONSES[cleaned]
    if not client:
        return "Missing GROQ_API_KEY in secrets."

    context = f"Saved stocks: {list(saved.values())}\nScraped stocks: {scraped}"
    try:
        result = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {
                    "role": "system",
                    "content": f"You are ishowspeed 2.0, a stock and financial planning assistant. Use this data:\n{context}",
                },
                {"role": "user", "content": question},
            ],
        )
        return result.choices[0].message.content
    except Exception as e:
        return f"AI error: {e}"


st.title("ishowspeed 2.0")
st.session_state.setdefault("messages", [])
st.session_state.setdefault("scraped", [])

chat_tab, scrape_tab, db_tab, export_tab = st.tabs(["Chat", "Stocks", "Database", "Export"])

with chat_tab:
    for msg in st.session_state.messages:
        st.chat_message(msg["role"]).write(msg["content"])

with scrape_tab:
    source = st.selectbox("Choose a stock list", list(URLS.keys()))
    if st.button("Scrape Stocks"):
        st.session_state.scraped, err = scrape_stocks(source)
        if err:
            st.error(err)

    filter_text = st.text_input("Filter scraped stocks").lower()
    filtered = [s for s in st.session_state.scraped if filter_text in f"{s['ticker']} {s['details']}".lower()]

    for s in filtered:
        st.write(f"**{s['ticker']}** — {s['details']} *({s['source']})* | Numbers: {s['stats']}")

    selected = st.multiselect("Select stocks to save", [s["ticker"] for s in filtered])
    if st.button("Save Selected"):
        count = 0
        for s in filtered:
            if s["ticker"] in selected:
                save_stock(s["ticker"], s)
                count += 1
        st.success(f"Saved {count} stock(s) to the database!")

with db_tab:
    search = st.text_input("Search saved stocks").lower()
    saved = load_stocks()
    matches = {k: v for k, v in saved.items() if search in f"{k} {v}".lower()}
    st.json(matches)

    edit_ticker = st.text_input("Ticker to Update or Delete").strip().upper()
    new_details = st.text_input("Updated Details")
    if st.button("Update Record") and edit_ticker:
        if update_stock(edit_ticker, new_details):
            st.success(f"Updated {edit_ticker}")
            st.rerun()
        else:
            st.warning("Ticker not found.")
    if st.button("Delete Record") and edit_ticker:
        if delete_stock(edit_ticker):
            st.success(f"Deleted {edit_ticker}")
            st.rerun()
        else:
            st.warning("Ticker not found.")

with export_tab:
    csv_text = to_csv(load_stocks().values())
    if st.button("Save CSV to Disk"):
        with open(CSV_FILE, "w", encoding="utf-8") as f:
            f.write(csv_text)
        st.success(f"Saved to {CSV_FILE}")

    if st.button("Read Saved CSV"):
        if os.path.exists(CSV_FILE):
            with open(CSV_FILE, "r", encoding="utf-8") as f:
                st.text(f.read())
        else:
            st.warning(f"{CSV_FILE} does not exist yet.")

    st.download_button("Download CSV", csv_text, file_name=CSV_FILE, mime="text/csv")

if prompt := st.chat_input("Ask ishowspeed 2.0 about stocks or financial planning..."):
    answer = ask_bot(prompt, load_stocks(), st.session_state.scraped)
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.messages.append({"role": "assistant", "content": answer})
    st.rerun()
