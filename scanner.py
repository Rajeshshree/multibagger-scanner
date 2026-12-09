import os
import sys
import time
import datetime as dt
import requests
import pandas as pd
from bs4 import BeautifulSoup
from io import StringIO


def need(name):
    val = os.environ.get(name, "").strip()
    if not val:
        print(f"ERROR: secret {name} is missing or empty.")
        sys.exit(1)
    return val


SHEET_WEBHOOK_URL = need("SHEET_WEBHOOK_URL")
SHEET_SECRET = need("SHEET_SECRET")

HIST_FILE = "history.csv"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}

QUERY = """Market Capitalization > 300 AND
Market Capitalization < 5000 AND
Sales growth 5Years > 18 AND
Profit growth 5Years > 22 AND
Sales growth 3Years > 15 AND
Return on capital employed > 20 AND
Average return on capital employed 3Years > 18 AND
Return on equity > 16 AND
Debt to equity < 0.4 AND
Interest Coverage Ratio > 5 AND
Promoter holding > 45 AND
Pledged percentage < 1 AND
OPM 5Year > 12 AND
Volume > 25000"""


def fetch_page(page):
    params = {
        "sort": "",
        "order": "",
        "source_id": "",
        "query": QUERY,
        "limit": 50,
        "page": page,
    }
    url = "https://www.screener.in/screen/raw/"
    r = requests.get(url, params=params, headers=HEADERS, timeout=40)
    print(f"Page {page}: HTTP {r.status_code}, {len(r.text)} bytes")

    if r.status_code != 200:
        return None

    soup = BeautifulSoup(r.text, "lxml")
    table = soup.find("table", class_="data-table")

    if table is None:
        table = soup.find("table")

    if table is None:
        print(f"Page {page}: no <table> found in HTML")
        return None

    try:
        df = pd.read_html(StringIO(str(table)))[0]
    except Exception as e:
        print(f"Page {page}: parse failed: {e}")
        return None

    return df


def fetch_screen():
    frames = []
    for page in range(1, 6):
        df = fetch_page(page)
        if df is None or df.empty:
            break
        if "Name" not in df.columns:
            print(f"Page {page}: Name column missing, columns = {list(df.columns)}")
            break
        df = df[df["Name"].notna()]
        df = df[df["Name"].astype(str) != "Name"]
        if df.empty:
            break
        frames.append(df)
        time.sleep(2)

    if not frames:
        return pd.DataFrame()

    out = pd.concat(frames, ignore_index=True)
    out = out[out["Name"].astype(str).str.len() > 1]
    out = out.drop_duplicates(subset=["Name"])
    return out


def num(x):
    try:
        return float(str(x).replace(",", "").replace("%", "").strip())
    except Exception:
        return 0.0


def score_row(r):
    sales_g = num(r.get("Sales var 3Yrs"))
    profit_g = num(r.get("Profit var 3Yrs"))
    roce = num(r.get("ROCE"))
    roe = num(r.get("ROE"))
    de = num(r.get("Debt / Eq"))
    pe = num(r.get("P/E"))

    g_score = min(sales_g * 0.4 + profit_g * 0.6, 30)
    q_score = min((roce + roe) / 2 * 0.75, 30)
    b_score = max(0, 15 * (1 - de / 0.4))

    peg = pe / max(profit_g, 1)
    if peg < 0.8:
        v_score = 15
    elif peg < 1.2:
        v_score = 10
    elif peg < 2:
        v_score = 5
    else:
        v_score = 0

    return round(g_score + q_score + b_score + v_score, 1), round(peg, 2)


def load_previous_names():
    if not os.path.exists(HIST_FILE):
        return set()
    try:
        old = pd.read_csv(HIST_FILE)
        if "Name" in old.columns:
            return set(old["Name"].astype(str))
    except Exception:
        pass
    return set()


def clean_value(x):
    if pd.isna(x):
        return ""
    return str(x)


def post_to_sheet(payload):
    url = f"{SHEET_WEBHOOK_URL}?key={SHEET_SECRET}"
    resp = requests.post(url, json=payload, timeout=60)
    print("Sheet response:", resp.status_code, resp.text[:200])
    return resp


def main():
    df = fetch_screen()
    run_date = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if df.empty:
        print("No companies passed or no data.")
        post_to_sheet({"run_date": run_date, "rows": []})
        return

    scores = df.apply(score_row, axis=1, result_type="expand")
    df["Score"] = scores[0]
    df["PEG"] = scores[1]

    prev = load_previous_names()
    curr = set(df["Name"].astype(str))
    new_names = curr - prev

    df = df.sort_values("Score", ascending=False)

    rows = []
    for _, r in df.iterrows():
        row = {col: clean_value(r.get(col, "")) for col in df.columns}
        row["NewEntry"] = "YES" if row.get("Name", "") in new_names else ""
        rows.append(row)

    post_to_sheet({"run_date": run_date, "rows": rows})

    df[["Name", "Score", "PEG"]].to_csv(HIST_FILE, index=False)
    os.makedirs("runs", exist_ok=True)
    df.to_csv(f"runs/{dt.date.today()}.csv", index=False)


if __name__ == "__main__":
    main()
