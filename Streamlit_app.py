import csv, io, re, shelve, requests
import streamlit as st
from bs4 import BeautifulSoup
from groq import Groq

URL, DB, CSV = "https://books.toscrape.com/", "products_db", "products.csv"
client = Groq(api_key=st.secrets["GROQ_API_KEY"]) if "GROQ_API_KEY" in st.secrets else None

def db_op(action="load", key=None, rec=None):
    with shelve.open(DB) as db:
        if action == "save": db[key] = rec
        elif action == "delete": db.pop(key, None)
        return dict(db)

def scrape():
    try:
        soup = BeautifulSoup(requests.get(URL, timeout=10).text, "html.parser")
        return [{"name": p.h3.a["title"],
                 "price": float(re.findall(r"\d+\.\d+", p.select_one(".price_color").text)[0]),
                 "availability": p.select_one(".instock").get_text(strip=True)}
                for p in soup.select("article.product_pod")], None
    except Exception as e:
        return [], f"Scrape error: {e}"

def to_csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["name", "price", "availability"])
    w.writeheader(); w.writerows(rows)
    return buf.getvalue()

def reply(q, saved, scraped):
    if not client: return "Missing GROQ_API_KEY in secrets."
    ctx = f"Saved: {list(saved.values())}\nScraped: {scraped}"
    r = client.chat.completions.create(model="openai/gpt-oss-20b", messages=[
        {"role": "system", "content": f"Product assistant. Use only this data:\n{ctx}"},
        {"role": "user", "content": q}])
    return r.choices[0].message.content

st.title("Product Tracker")
st.session_state.setdefault("msgs", [])
st.session_state.setdefault("scraped", [])
chat_tab, scrape_tab, db_tab, csv_tab = st.tabs(["Chat", "Scrape", "Database", "Export"])

with chat_tab:
    for m in st.session_state.msgs:
        st.chat_message(m["role"]).write(m["content"])

with scrape_tab:
    if st.button("Scrape / Refresh"):
        st.session_state.scraped, err = scrape()
        if err: st.error(err)
    q_name = st.text_input("Filter by name").lower()
    max_p = st.number_input("Max price ($)", min_value=0.0, value=100.0, step=5.0)
    filtered = [p for p in st.session_state.scraped if q_name in p["name"].lower() and p["price"] <= max_p]
    for r in filtered:
        st.write(f"**{r['name']}** — ${r['price']:.2f} ({r['availability']})")
    selected = st.multiselect("Select products to save", [r["name"] for r in filtered])
    if st.button("Save Selected"):
        for r in filtered:
            if r["name"] in selected: db_op("save", r["name"], r)
        st.success(f"Saved {len(selected)} product(s)")

with db_tab:
    search = st.text_input("Search saved").lower()
    name = st.text_input("Product Name")
    price = st.number_input("Price ($)", min_value=0.0, step=1.0)
    stock = st.text_input("Availability", value="In stock")
    c1, c2, c3 = st.columns(3)
    if c1.button("Add") and name: db_op("save", name, {"name": name, "price": price, "availability": stock})
    if c2.button("Update") and name in db_op(): db_op("save", name, {"name": name, "price": price, "availability": stock})
    if c3.button("Delete") and name: db_op("delete", name)
    st.json({k: v for k, v in db_op().items() if search in k.lower()})

with csv_tab:
    data = to_csv(db_op().values())
    if st.button("Save CSV to Disk"): open(CSV, "w", encoding="utf-8").write(data)
    st.download_button("Download CSV", data, file_name=CSV, mime="text/csv")

if q := st.chat_input("Ask about products..."):
    st.session_state.msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": reply(q, db_op(), st.session_state.scraped)}]
    st.rerun()
