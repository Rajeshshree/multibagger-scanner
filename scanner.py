import os
import io
import time
import datetime as dt
import requests
import pandas as pd

SHEET_WEBHOOK_URL = os.environ["https://script.google.com/macros/s/AKfycbxNl4GSTENfT4dt2RznBSbI0zfY8gUEK4tWJ-lbb3pLp5S2dAp5wKPrTnBjwiYrEy05sA/exec"]
SHEET_SECRET = os.environ["scanner-secret-151108"]

HIST_FILE = "history.csv"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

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


def fetch_screen():
    frames = []

    for page in range(1, 6):
        params = {
            "sort": "",
            "order": "",
            "source_id": "",
            "query": QUERY,
            "limit": 50,
            "page": page,
        }
        url = "https://www.screener.in/screen/raw/"
        r = requests.get(url, params=params, headers=HEADERS, timeout=30)

        if r.status_code != 200:
            print("HTTP", r.status_code, "on page", page)
            break

        try:
            tables = pd.read_html(io.StringIO(r.text))
        except Exception as e:
            print("No table on page", page, str(e))
            break

        if not tables:
            break

        t = tables[0]

        if "Name" not in t.columns:
            break

        t = t[t["Name"].notna()]
        t = t[t["Name"].astype(str) != "Name"]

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
    sales_growth = num(r.get("Sales var 3Yrs"))
    profit_growth = num(r.get("Profit var 3Yrs"))
    roce = num(r.get("ROCE"))
    roe = num(r.get("ROE"))
    debt_eq = num(r.get("Debt / Eq"))
    pe = num(r.get("P/E"))

    growth_score = min((sales_growth * 0.4) + (profit_growth * 0.6), 30)
    quality_score = min(((roce + roe) / 2) * 0.75, 30)
    balance_score = max(0, 15 * (1 - debt_eq / 0.4))

    growth_for_peg = max(profit_growth, 1)
    peg = pe / growth_for_peg

    if peg < 0.8:
        valuation_score = 15
    elif peg < 1.2:
        valuation_score = 10
    elif peg < 2:
        valuation_score = 5
    else:
        valuation_score = 0

    total_score = growth_score + quality_score + balance_score + valuation_score

    return round(total_score, 1), round(peg, 2)


def load_previous_names():
    if os.path.exists(HIST_FILE):
        try:
            old = pd.read_csv(HIST_FILE)
            if "Name" in old.columns:
                return set(old["Name"].astype(str))
        except Exception:
            return set()

    return set()


def clean_value(x):
    if pd.isna(x):
        return ""
    return str(x)


def post_to_google_sheet(df, new_names):
    run_date = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    df = df.sort_values("Score", ascending=False)

    rows = []
    for _, r in df.iterrows():
        name = clean_value(r.get("Name", ""))
        row = {}

        for col in df.columns:
            row[col] = clean_value(r.get(col, ""))

        row["NewEntry"] = "YES" if name in new_names else ""
        rows.append(row)

    payload = {
        "run_date": run_date,
        "rows": rows
    }

    url = f"{SHEET_WEBHOOK_URL}?key={SHEET_SECRET}"

    response = requests.post(url, json=payload, timeout=60)

    print("Google Sheet response:", response.status_code, response.text)

    if response.status_code != 200:
        raise Exception("Google Sheet update failed")


def main():
    df = fetch_screen()

    if df.empty:
        print("No data found or 0 companies passed.")
        empty_payload = {
            "run_date": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "rows": []
        }
        url = f"{SHEET_WEBHOOK_URL}?key={SHEET_SECRET}"
        response = requests.post(url, json=empty_payload, timeout=60)
        print("Google Sheet response:", response.status_code, response.text)
        return

    scores = df.apply(score_row, axis=1, result_type="expand")
    df["Score"] = scores[0]
    df["PEG"] = scores[1]

    prev_names = load_previous_names()
    current_names = set(df["Name"].astype(str))
    new_names = current_names - prev_names

    post_to_google_sheet(df, new_names)

    df[["Name", "Score", "PEG"]].to_csv(HIST_FILE, index=False)

    os.makedirs("runs", exist_ok=True)
    df.to_csv(f"runs/{dt.date.today()}.csv", index=False)


if __name__ == "__main__":
    main()
