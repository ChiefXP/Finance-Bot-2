import csv, io, re, shelve, requests
import streamlit as st
from bs4 import BeautifulSoup
from groq import Groq

URL, DB, CSV = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "finance_db", "finance_records.csv"
client = Groq(api_key=st.secrets["GROQ_API_KEY"]) if "GROQ_API_KEY" in st.secrets else None

def db_op(action="load", key=None, rec=None):
    with shelve.open(DB) as db:
        if action == "save": db[key] = rec
        elif action == "delete": db.pop(key, None)
        return dict(db)

def scrape():
    try:
        r = requests.get(URL, headers={"User-Agent": "IT140Bot/1.0"}, timeout=10)
        rows = BeautifulSoup(r.text, "html.parser").find("table", id="constituents").find_all("tr")[1:16]
        return [{"ticker": c[0], "company": c[1], "sector": c[2],
                 "founded": (re.findall(r"\d{4}", c[7]) or ["N/A"])[0]}
                for c in ([td.get_text(strip=True) for td in row.find_all("td")] for row in rows)], None
    except Exception as e:
        return [], f"Scrape error: {e}"

def to_csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["ticker", "company", "sector", "founded"])
    w.writeheader(); w.writerows(rows)
    return buf.getvalue()

def reply(q, saved, scraped):
    if not client: return "Missing GROQ_API_KEY in secrets."
    ctx = f"Saved stocks: {list(saved.values())}\nScraped S&P 500 stocks: {scraped}"
    r = client.chat.completions.create(model="openai/gpt-oss-20b", messages=[
        {"role": "system", "content": f"You are ishowspeed 2.0, a stock and financial planning assistant. Use this data when relevant:\n{ctx}"},
        {"role": "user", "content": q}])
    return r.choices[0].message.content

st.title("ishowspeed 2.0")
st.session_state.setdefault("msgs", [])
st.session_state.setdefault("scraped", [])
chat_tab, scrape_tab, db_tab, csv_tab = st.tabs(["Chat", "Stocks", "Database", "Export"])

with chat_tab:
    for m in st.session_state.msgs:
        st.chat_message(m["role"]).write(m["content"])

with scrape_tab:
    if st.button("Scrape / Refresh Stocks"):
        st.session_state.scraped, err = scrape()
        if err: st.error(err)
    f = st.text_input("Filter by ticker, company, or sector").lower()
    filtered = [s for s in st.session_state.scraped if f in f"{s['ticker']} {s['company']} {s['sector']}".lower()]
    for s in filtered:
        st.write(f"**{s['ticker']}** — {s['company']} ({s['sector']}, est. {s['founded']})")
    selected = st.multiselect("Select stocks to save", [s["ticker"] for s in filtered])
    if st.button("Save Selected"):
        for s in filtered:
            if s["ticker"] in selected: db_op("save", s["ticker"], s)
        st.success(f"Saved {len(selected)} stock(s)")

with db_tab:
    search = st.text_input("Search saved stocks").lower()
    ticker = st.text_input("Ticker").upper()
    company = st.text_input("Company")
    sector = st.text_input("Sector")
    founded = st.text_input("Founded Year", value="N/A")
    c1, c2, c3 = st.columns(3)
    if c1.button("Add") and re.match(r"^[A-Z]{1,5}(\.[A-Z])?$", ticker):
        db_op("save", ticker, {"ticker": ticker, "company": company, "sector": sector, "founded": founded})
    if c2.button("Update") and ticker in db_op():
        db_op("save", ticker, {"ticker": ticker, "company": company, "sector": sector, "founded": founded})
    if c3.button("Delete") and ticker:
        db_op("delete", ticker)
    st.json({k: v for k, v in db_op().items() if search in f"{k} {v}".lower()})

with csv_tab:
    data = to_csv(db_op().values())
    if st.button("Save CSV to Disk"): open(CSV, "w", encoding="utf-8").write(data)
    st.download_button("Download CSV", data, file_name=CSV, mime="text/csv")

if q := st.chat_input("Ask ishowspeed 2.0 about stocks or financial planning..."):
    st.session_state.msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": reply(q, db_op(), st.session_state.scraped)}]
    st.rerun()
