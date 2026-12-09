import os, io, time, datetime as dt
import requests, pandas as pd
SCREEN_ID = os.environ["SCREEN_ID"]
WA_PHONE  = os.environ["WA_PHONE"]
WA_KEY    = os.environ["WA_APIKEY"]
HIST_FILE = "history.csv"
HEADERS   = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
def fetch_screen():
"""Screener.in ના public screen ના બધા પેજ વાંચે છે."""
frames = []
for page in range(1, 6):                      # 5 પેજ = 125 કંપની સુધી
url = f"https://www.screener.in/screens/{SCREEN_ID}/?page={page}"
r = requests.get(url, headers=HEADERS, timeout=30)
if r.status_code != 200:
break
try:
t = pd.read_html(io.StringIO(r.text))[0]
except (ValueError, IndexError):
break
t = t[t["Name"].notna() & (t["Name"] != "Name")]
if t.empty:
break
frames.append(t)
if not frames:
return pd.DataFrame()
df = pd.concat(frames, ignore_index=True)
return df
def num(x):
try:
PYTHON
time.sleep(2)                             # સવર પર દયા રાખો
df = df[df["Name"].str.len() > 1].drop_duplicates(subset=["Name"])
return float(str(x).replace(",", "").replace("%", "").strip())
except Exception:
return 0.0
def score_row(r):
g = min(num(r.get("Sales var 3Yrs")) * 0.4 + num(r.get("Profit var 3Yrs")) * 0.6, 30)
q = min((num(r.get("ROCE")) + num(r.get("ROE"))) / 2 * 0.75, 30)
de = num(r.get("Debt / Eq"))
b = max(0, 15 * (1 - de / 0.4))
pe, gr = num(r.get("P/E")), max(num(r.get("Profit var 3Yrs")), 1)
peg = pe / gr
v = 15 if peg < 0.8 else 10 if peg < 1.2 else 5 if peg < 2 else 0
return round(g + q + b + v, 1), round(peg, 2)
def build_report(df, new, dropped):
    today = dt.datetime.now().strftime("%d-%b-%Y")
    L = [f"*MULTIBAGGER SCANNER* | {today}", f"પાસ થયેલી કંપનીઓ: {len(df)}", ""]
    top = df.sort_values("Score", ascending=False).head(12)
    L.append("*TOP CANDIDATES*")
    for i, (_, r) in enumerate(top.iterrows(), 1):
        tag = " NEW" if r["Name"] in new else ""
        L.append(f"{i}. {r['Name']}{tag}")
        cmp_ = r.get("CMP", "-")
        pe = r.get("P/E", "-")
        roce = r.get("ROCE", "-")
        de = r.get("Debt / Eq", "-")
        L.append(f"   Score {r['Score']} | CMP {cmp_} | PE {pe} | PEG {r['PEG']} | ROCE {roce}% | D/E {de}")
    if new:
        L.append("")
        L.append("*NEW ENTRIES આજે*")
        L.append(", ".join(sorted(new)))
    if dropped:
        L.append("")
        L.append("*બહાર નીકળી ગઈ*")
        L.append(", ".join(sorted(dropped)))
    L.append("")
    L.append("આ ફક્ત સ્ક્રીનિંગ આઉટપુટ છે, ખરીદીની સલાહ નથી.")
    L.append("ખરીદતાં પહેલાં annual report અને concall વાંચો.")
    return "\n".join(L)
def send_whatsapp(text):
"""WhatsApp 4096 અક્ષરની મયાદા — ટુકડા કરીને મોકલે છે."""
chunks, cur = [], ""
for line in text.split("\n"):
if len(cur) + len(line) > 900:
chunks.append(cur); cur = ""
cur += line + "\n"
chunks.append(cur)
for c in chunks:
requests.get("https://api.callmebot.com/whatsapp.php",
params={"phone": WA_PHONE, "text": c, "apikey": WA_KEY},
timeout=40)
time.sleep(12)        # CallMeBot rate limit
def main():
df = fetch_screen()
if df.empty:
send_whatsapp("Scanner: આજે ડેટા મળ્યો નથી અથવા 0 કંપની પાસ થઈ.")
return
scores = df.apply(score_row, axis=1, result_type="expand")
df["Score"], df["PEG"] = scores[0], scores[1]
prev = set()
if os.path.exists(HIST_FILE):
prev = set(pd.read_csv(HIST_FILE)["Name"].astype(str))
curr = set(df["Name"].astype(str))
send_whatsapp(build_report(df, curr - prev, prev - curr))
df[["Name", "Score", "PEG"]].to_csv(HIST_FILE, index=False)
df.to_csv(f"runs/{dt.date.today()}.csv", index=False)
if __name__ == "__main__":
os.makedirs("runs", exist_ok=True)
main()
