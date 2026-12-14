import csv
import os
import re
import shelve
import requests
from bs4 import BeautifulSoup
from groq import Groq
import streamlit as st

st.title(":green[ishowfinance]")

primaryColor = "green"

DB_NAME = "finance_db"
CSV_NAME = "finance_records.csv"

URLS = [
  "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "https://www.sec.gov/edgar/search/",
    "https://www.sec.gov/search-filings",
    "https://en.wikipedia.org/wiki/MarketWatch",
    "https://market.watch/",
]

RESPONSES = {
    "hello": "Hello! How can I assist you?",
    "hi": "Hi there!",
    "bye": "Goodbye! Have a great day!",
    "goodbye": "Goodbye! Have a good day!",
    "how are you?": "I'm here to help you with your finance questions!",
    "what is a budget?": "A budget is a plan for tracking your income, savings, and expenses.",
    "can you show me finance?": "Always.",
    "what else can you do?": "I am programmed to answer questions exclusively about finance.",
}

# Regex 1: extract dollar amounts or percentages; Regex 2: validate 1-5 letter tickers
AMOUNT_RE = re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?|\d+(?:\.\d+)?%")
TICKER_RE = re.compile(r"^[A-Z]{1,5}$")

groq_key = st.secrets.get("GROQ_API_KEY")
client = Groq(api_key=groq_key) if groq_key else None


def scrape_records(url: str, limit: int = 5) -> list[dict]:
    """Fetch a webpage and return at least `limit` structured records."""
    records = []
    try:
        response = requests.get(
            url,
            headers={"User-Agent": "IT140Bot/1.0 (student@example.edu)"},
            timeout=10,
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        for row in soup.select("table tr")[1:]:
            cols = [
                cell.get_text(" ", strip=True)
                for cell in row.find_all(["th", "td"])
                if cell.get_text(" ", strip=True)
            ]
            if len(cols) >= 2:
                summary = " | ".join(cols[1:3])
                records.append({
                    "title": cols[0][:50],
                    "info": summary[:100],
                    "amounts": AMOUNT_RE.findall(summary),
                })
            if len(records) >= limit:
                break
    except Exception as e:
        st.error(f"Scrape error: {e}")
    return records


def manage_db(action: str, key: str = "", data: dict | None = None) -> dict:
    """Perform Create, Read-All, Update, and Delete on a persistent shelve database."""
    with shelve.open(DB_NAME) as db:
        if action == "create" and key and data:
            db[key] = data
        elif action == "read_all":
            return dict(db)
        elif action == "update" and key and data and key in db:
            updated = db[key]
            updated.update(data)
            db[key] = updated
        elif action == "delete" and key in db:
            del db[key]
    return {}


def export_csv(records: dict, filename: str = CSV_NAME) -> str:
    """Write stored records to a CSV file using a context manager."""
    try:
        with open(filename, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["key", "title", "info"])
            for key, value in records.items():
                writer.writerow([key, value.get("title", ""), value.get("info", "")])
        return f"Exported {len(records)} records to {filename}."
    except Exception as e:
        return f"Export error: {e}"


def read_csv(filename: str = CSV_NAME) -> str:
    """Check if the CSV file exists before reading it."""
    if not os.path.exists(filename):
        return f"{filename} does not exist yet."
    try:
        with open(filename, "r", encoding="utf-8") as file:
            return file.read()
    except Exception as e:
        return f"Read error: {e}"


def get_bot_response(prompt: str, saved: dict, scraped: list[dict]) -> str:
    """Return a rule-based reply or query Groq using saved and scraped context."""
    cleaned = prompt.strip().lower()
    if cleaned in RESPONSES:
        return RESPONSES[cleaned]
    if not client:
        return "GROQ_API_KEY is missing in Streamlit secrets."

    context = f"Saved: {list(saved.items())[:3]} | Scraped: {scraped[:3]}"
    try:
        completion = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are ishowfinance, a blunt personal finance chatbot. "
                        f"Use this collected data when helpful: {context}"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        return completion.choices[0].message.content
    except Exception as e:
        return f"AI error: {e}"


if "messages" not in st.session_state:
    st.session_state.messages = []
if "scraped" not in st.session_state:
    st.session_state.scraped = []

tab_chat, tab_scrape, tab_db, tab_files = st.tabs(
    [":green[Chat]", ":green[Scrape]", ":green[Shelve CRUD]", ":green[CSV]"]
)

with tab_chat:
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

with tab_scrape:
    selected_url = st.selectbox("Select finance page", URLS)
    if st.button("Scrape 5 Records"):
        st.session_state.scraped = scrape_records(selected_url, 5)

    for index, item in enumerate(st.session_state.scraped):
        st.write(item)
        if st.button("Save Record", key=f"save_{index}"):
            manage_db("create", f"{item['title']}_{index}", item)
            st.success("Saved to shelve.")

    ticker_input = st.text_input("Validate Ticker (1-5 letters)")
    if ticker_input:
        is_valid = bool(TICKER_RE.match(ticker_input.strip().upper()))
        st.write("Valid ticker" if is_valid else "Invalid ticker")

with tab_db:
    all_records = manage_db("read_all")
    st.json(all_records)

    rec_key = st.text_input("Record Key")
    rec_title = st.text_input("Title")
    rec_info = st.text_input("Info")

    if st.button("Create") and rec_key:
        manage_db("create", rec_key, {"title": rec_title, "info": rec_info})
        st.rerun()
    if st.button("Update") and rec_key:
        manage_db("update", rec_key, {"title": rec_title, "info": rec_info})
        st.rerun()
    if st.button("Delete") and rec_key:
        manage_db("delete", rec_key)
        st.rerun()

with tab_files:
    if st.button("Export to CSV"):
        st.info(export_csv(manage_db("read_all"), CSV_NAME))
    if st.button("Read CSV"):
        st.text(read_csv(CSV_NAME))

user_prompt = st.chat_input("Ask ishowfinance a question here......")
if user_prompt:
    reply = get_bot_response(user_prompt, manage_db("read_all"), st.session_state.scraped)
    st.session_state.messages.append({"role": "user", "content": user_prompt})
    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.rerun()
