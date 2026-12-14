import csv,io,re,shelve,requests,streamlit as st
from bs4 import BeautifulSoup
from groq import Groq

URL="https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
ss=st.session_state;ss.setdefault("m",[]);ss.setdefault("s",[])
cli=Groq(api_key=st.secrets["GROQ_API_KEY"])if"GROQ_API_KEY"in st.secrets else None

def db(m="r",k=None,v=None):
 with shelve.open("finance_db")as d:
  if m=="w":d[k]=v
  elif m=="d":d.pop(k,0)
  return dict(d)

def scrape():
 try:
  rows=BeautifulSoup(requests.get(URL,headers={"User-Agent":"Bot/1"},timeout=9).text,"html.parser").find(id="constituents").find_all("tr")[1:16]
  return[{"ticker":c[0],"company":c[1],"sector":c[2],"founded":(re.findall(r"\d{4}",c[7])or["N/A"])[0]}for c in([x.get_text(strip=1)for x in r.find_all("td")]for r in rows)]
 except Exception as e:st.error(e);return[]

def to_csv(rows):
 b=io.StringIO();w=csv.DictWriter(b,["ticker","company","sector","founded"],extrasaction="ignore");w.writeheader();w.writerows(rows);return b.getvalue()

def reply(q):
 if not cli:return"Missing GROQ_API_KEY"
 return cli.chat.completions.create(model="openai/gpt-oss-20b",messages=[{"role":"system","content":f"ishowspeed 2.0, stock & financial planning bot. Saved:{list(db().values())} Scraped:{ss.s}"},{"role":"user","content":q}]).choices[0].message.content

st.title("ishowspeed 2.0")
t1,t2,t3,t4=st.tabs(["Chat","Stocks","Database","Export"])

with t1:
 for m in ss.m:st.chat_message(m["role"]).write(m["content"])

with t2:
 if st.button("Scrape"):ss.s=scrape()
 f=st.text_input("Filter").lower()
 fl=[x for x in ss.s if f in f"{x}".lower()]
 for x in fl:st.write(f"**{x['ticker']}** — {x['company']} ({x['sector']}, {x['founded']})")
 sel=st.multiselect("Select",[x["ticker"]for x in fl])
 if st.button("Save Selected"):
  for x in fl:
   if x["ticker"]in sel:db("w",x["ticker"],x)

with t3:
 q=st.text_input("Search").lower()
 t,co,se,fd=st.text_input("Ticker").upper(),st.text_input("Company"),st.text_input("Sector"),st.text_input("Founded","N/A")
 c1,c2,c3=st.columns(3)
 if c1.button("Add")and re.match(r"^[A-Z]{1,5}(\.[A-Z])?$",t):db("w",t,{"ticker":t,"company":co,"sector":se,"founded":fd})
 if c2.button("Update")and t in db():db("w",t,{"ticker":t,"company":co,"sector":se,"founded":fd})
 if c3.button("Delete"):db("d",t)
 st.json({k:v for k,v in db().items()if q in f"{k}{v}".lower()})

with t4:
 d=to_csv(db().values())
 if st.button("Save CSV"):open("finance.csv","w",encoding="utf-8").write(d)
 st.download_button("Download CSV",d,"finance.csv","text/csv")

if q:=st.chat_input("Ask ishowspeed 2.0..."):
 ss.m+=[{"role":"user","content":q},{"role":"assistant","content":reply(q)}];st.rerun()
