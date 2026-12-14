import csv, os, re, shelve, requests
from bs4 import BeautifulSoup
from groq import Groq
import streamlit as st

st.title("ishowfinance")
DB, CSV = "finance_db", "finance_records.csv"
URLS = ["https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "https://www.sec.gov/edgar/search/"]
RESPONSES = {"hello": "Hello! How can I assist you?", "what is a budget?": "A budget tracks income, savings, and expenses."}
MONEY_RE, TICKER_RE = re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?|\d+(?:\.\d+)?%"), re.compile(r"^[A-Z]{1,5}$")
client = Groq(api_key=st.secrets.get("GROQ_API_KEY")) if st.secrets.get("GROQ_API_KEY") else None

def scrape_finance(url, n=5):
    try:
        r = requests.get(url, headers={"User-Agent": "IT140Bot/1.0"}, timeout=10); r.raise_for_status()
        rows = BeautifulSoup(r.text, "html.parser").select("table tr")
        out = [{"title": c[0][:50], "info": " | ".join(c[1:3])[:100], "tags": MONEY_RE.findall(" ".join(c))}
               for tr in rows[1:] if len(c := [td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"]) if td.get_text(strip=True)]) >= 2]
        return out[:n]
    except Exception as e: st.error(f"Scrape error: {e}"); return []

def crud(op, k="", v=None):
    with shelve.open(DB) as db:
        if op == "c" and k and v: db[k] = v
        elif op == "r": return dict(db)
        elif op == "u" and k and v and k in db: cur = db[k]; cur.update(v); db[k] = cur
        elif op == "d" and k in db: del db[k]
    return {}

def reply(q, saved, scraped):
    if q.strip().lower() in RESPONSES: return RESPONSES[q.strip().lower()]
    if not client: return "Missing GROQ_API_KEY in secrets."
    try:
        return client.chat.completions.create(model="openai/gpt-oss-20b", messages=[
            {"role": "system", "content": f"Blunt finance bot. Data: {list(saved.items())[:3]} {scraped[:3]}"},
            {"role": "user", "content": q}]).choices[0].message.content
    except Exception as e: return f"AI error: {e}"

st.session_state.setdefault("msgs", []); st.session_state.setdefault("scraped", [])
t1, t2, t3, t4 = st.tabs(["Chat", "Scrape", "Shelve", "CSV"])
with t1:
    for m in st.session_state.msgs:
        with st.chat_message(m["role"]): st.markdown(m["content"])
with t2:
    if st.button("Scrape 5"): st.session_state.scraped = scrape_finance(st.selectbox("URL", URLS), 5)
    for i, item in enumerate(st.session_state.scraped):
        st.write(item, f"Valid ticker: {bool(TICKER_RE.match(item['title']))}")
        if st.button("Save", key=f"sv{i}"): crud("c", f"{item['title']}_{i}", item)
with t3:
    recs = crud("r"); st.json(recs)
    k, t, info = st.text_input("Key"), st.text_input("Title"), st.text_input("Info")
    if st.button("Create/Save") and k: crud("c", k, {"title": t, "info": info}); st.rerun()
    if st.button("Update") and k: crud("u", k, {"title": t, "info": info}); st.rerun()
    if st.button("Delete") and k: crud("d", k); st.rerun()
with t4:
    if st.button("Export CSV") and (recs := crud("r")):
        with open(CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["key", "title", "info"]); [w.writerow([k, v.get("title", ""), v.get("info", "")]) for k, v in recs.items()]
    if st.button("Read CSV"):
        st.text(open(CSV, encoding="utf-8").read() if os.path.exists(CSV) else "CSV not found.")
if q := st.chat_input("Ask ishowfinance..."):
    st.session_state.msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": reply(q, crud("r"), st.session_state.scraped)}]
    st.rerun()
