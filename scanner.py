import os
import io
import time
import datetime as dt
import requests
import pandas as pd

SCREEN_ID = os.environ["SCREEN_ID"]
WA_PHONE = os.environ["WA_PHONE"]
WA_KEY = os.environ["WA_APIKEY"]
HIST_FILE = "history.csv"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def fetch_screen():
    frames = []
    for page in range(1, 6):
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
        time.sleep(2)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    df = df[df["Name"].astype(str).str.len() > 1]
    df = df.drop_duplicates(subset=["Name"])
    return df


def num(x):
    try:
        return float(str(x).replace(",", "").replace("%", "").strip())
    except Exception:
        return 0.0


def score_row(r):
    g = min(num(r.get("Sales var 3Yrs")) * 0.4 + num(r.get("Profit var 3Yrs")) * 0.6, 30)
    q = min((num(r.get("ROCE")) + num(r.get("ROE"))) / 2 * 0.75, 30)
    de = num(r.get("Debt / Eq"))
    b = max(0, 15 * (1 - de / 0.4))
    pe = num(r.get("P/E"))
    gr = max(num(r.get("Profit var 3Yrs")), 1)
    peg = pe / gr
    v = 15 if peg < 0.8 else 10 if peg < 1.2 else 5 if peg < 2 else 0
    return round(g + q + b + v, 1), round(peg, 2)


def build_report(df, new, dropped):
    today = dt.datetime.now().strftime("%d-%b-%Y")
    lines = []
    lines.append(f"*MULTIBAGGER SCANNER* | {today}")
    lines.append(f"Passed: {len(df)}")
    lines.append("")
    lines.append("*TOP CANDIDATES*")
    top = df.sort_values("Score", ascending=False).head(12)
    i = 0
    for _, r in top.iterrows():
        i = i + 1
        tag = " NEW" if r["Name"] in new else ""
        cmp_ = r.get("CMP", "-")
        pe = r.get("P/E", "-")
        roce = r.get("ROCE", "-")
        de = r.get("Debt / Eq", "-")
        lines.append(f"{i}. {r['Name']}{tag}")
        lines.append(f"Score {r['Score']} | CMP {cmp_} | PE {pe} | PEG {r['PEG']} | ROCE {roce} | DE {de}")
    if new:
        lines.append("")
        lines.append("*NEW ENTRIES*")
        lines.append(", ".join(sorted(new)))
    if dropped:
        lines.append("")
        lines.append("*DROPPED OUT*")
        lines.append(", ".join(sorted(dropped)))
    lines.append("")
    lines.append("Screening output only, not buy advice.")
    return "\n".join(lines)


def send_whatsapp(text):
    chunks = []
    cur = ""
    for line in text.split("\n"):
        if len(cur) + len(line) > 900:
            chunks.append(cur)
            cur = ""
        cur = cur + line + "\n"
    chunks.append(cur)
    for c in chunks:
        params = {"phone": WA_PHONE, "text": c, "apikey": WA_KEY}
        requests.get("https://api.callmebot.com/whatsapp.php", params=params, timeout=40)
        time.sleep(12)


def main():
    df = fetch_screen()
    if df.empty:
        send_whatsapp("Scanner: no data today or 0 companies passed.")
        return
    scores = df.apply(score_row, axis=1, result_type="expand")
    df["Score"] = scores[0]
    df["PEG"] = scores[1]
    prev = set()
    if os.path.exists(HIST_FILE):
        prev = set(pd.read_csv(HIST_FILE)["Name"].astype(str))
    curr = set(df["Name"].astype(str))
    report = build_report(df, curr - prev, prev - curr)
    send_whatsapp(report)
    df[["Name", "Score", "PEG"]].to_csv(HIST_FILE, index=False)
    df.to_csv(f"runs/{dt.date.today()}.csv", index=False)


if __name__ == "__main__":
    os.makedirs("runs", exist_ok=True)
    main()
