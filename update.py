#!/usr/bin/env python3
"""Refresh the product list in index.html from the HSE-PCRS CSV download.
Leaves index.html untouched and exits non-zero if the site is down or the data looks wrong."""
import csv, datetime, io, json, re, sys, time, urllib.request
from pathlib import Path

URL = "https://www.sspcrs.ie/druglist/search/category/5.csv"
PAGE = Path(__file__).resolve().parent / "index.html"
MIN_ROWS, MAX_DROP, HEARTBEAT_DAYS = 300, 0.10, 7

def fetch():
    for attempt in (1, 2, 3):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "nutrition-picker (daily refresh)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8-sig")
        except Exception as e:
            print(f"Attempt {attempt}/3 failed: {e}", file=sys.stderr)
            if attempt < 3:
                time.sleep(60 * attempt)
    sys.exit("PCRS download failed; page left unchanged")

def rows(text):
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        code, name, size = (str(r.get(k) or "").strip() for k in ("Code", "Drug Name", "Pack Size"))
        if not (code.isdigit() and name and size):
            sys.exit(f"Unexpected row or columns (code {code!r}); page left unchanged")
        out.append([code, name, size])
    return sorted(out, key=lambda x: x[1].lower())

def main(text=None, today=None):
    today = today or datetime.date.today()
    new = rows(text if text is not None else fetch())
    page = PAGE.read_text(encoding="utf-8")
    m = re.search(r"^let P=(\[.*?\]);", page, re.M)
    meta = re.search(r"const ASOF='([^']*)',CHECKED='([^']*)';", page)
    if not (m and meta):
        sys.exit("index.html markers not found")
    old = json.loads(m.group(1).replace("<\\/", "</"))
    if len(new) <= MIN_ROWS or len(new) < len(old) * (1 - MAX_DROP):
        sys.exit(f"Only {len(new)} rows (currently {len(old)}); page left unchanged")
    if len({r[0] for r in new}) != len(new):
        sys.exit("Duplicate codes; page left unchanged")
    codes = {r[0] for r in new}
    for var in "AB":
        listed = re.search(rf"const {var}=new Set\('([\d ]+)'", page).group(1).split()
        gone = [c for c in listed if c not in codes]
        if gone:
            print(f"::warning::List {var} codes missing from PCRS data: {' '.join(gone)}")
    changed = sorted(map(tuple, new)) != sorted((str(a), b, str(c)) for a, b, c in old)
    last = datetime.date.fromisoformat(meta.group(2))
    if not changed and (today - last).days < HEARTBEAT_DAYS:
        print("No change")
        return
    asof = today.isoformat() if changed else meta.group(1)
    data = json.dumps(new if changed else old, ensure_ascii=False).replace("</", "<\\/")
    page = page[:m.start(1)] + data + page[m.end(1):]
    page = re.sub(r"const ASOF='[^']*',CHECKED='[^']*';", f"const ASOF='{asof}',CHECKED='{today.isoformat()}';", page)
    PAGE.write_text(page, encoding="utf-8")
    print(f"Updated: {len(new)} products, data changed: {changed}")

if __name__ == "__main__":
    main()
