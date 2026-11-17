#!/usr/bin/env python3
"""Refresh devsite/coverage.json: which transit systems each data server has,
and whether each one has live (real-time) times. The Feeds page's two tables
are built from that file, so build.py itself needs no network.

    python3 devsite/coverage.py      then   ./release.sh devsite

ETR (realfeeds):  read from ttapi/feeds_real.yaml. "Live" = the feed has a
                  real-time TripUpdates URL configured.
Upstream (TJ's tt.horner.tj): the feed list comes from its public /feeds; live
                  status comes from upstream's published feed library
                  (docs/configuration/feed-library.md, "drawn directly from its
                  feeds.yaml"): a real-time URL or a OneBusAway server = live.
                  A feed missing from the library is written as live: null.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "coverage.json")
ETR_YAML = "/home/mickun/docker/web/ttapi/feeds_real.yaml"
UP_FEEDS = "https://tt.horner.tj/feeds"
UP_LIB = "https://raw.githubusercontent.com/tjhorner/transit-tracker-api/main/docs/configuration/feed-library.md"
UA = {"User-Agent": "etr-devsite-coverage"}

PROVINCES = ["British Columbia", "Alberta", "Saskatchewan", "Manitoba", "Ontario", "Quebec",
             "New Brunswick", "Nova Scotia", "Prince Edward Island", "Newfoundland and Labrador"]


# Upstream Canadian feeds: province for grouping. ETR doesn't carry the last
# four, so their weekday trips are counted from the schedule file TJ uses.
TJ_PROVINCE = {"ets": "Alberta", "translink": "British Columbia", "wpt": "Manitoba",
               "ttc": "Ontario", "oct": "Ontario", "stm": "Quebec", "rtc": "Quebec"}

TRIPS_SQL = """
WITH svc AS (
  SELECT feed_code, service_id FROM calendar
   WHERE {dow} = 1 AND DATE '{day}' BETWEEN start_date AND end_date
  UNION
  SELECT feed_code, service_id FROM calendar_dates WHERE date = DATE '{day}' AND exception_type = 1
  EXCEPT
  SELECT feed_code, service_id FROM calendar_dates WHERE date = DATE '{day}' AND exception_type = 2)
SELECT t.feed_code, count(*) FROM trips t
  JOIN svc s ON s.feed_code = t.feed_code AND s.service_id = t.service_id GROUP BY 1;
"""


def trips_day():
    """Next Wednesday at least 2 days out: a typical weekday inside every
    feed's current schedule."""
    d = dt.date.today() + dt.timedelta(days=2)
    return d + dt.timedelta(days=(2 - d.weekday()) % 7)


def etr_trips(day):
    """Scheduled trips per feed on `day`, from the realfeeds database
    (read-only). No feed uses frequencies.txt, so trips are all listed."""
    sql = TRIPS_SQL.format(dow=day.strftime("%A").lower(), day=day.isoformat())
    out = subprocess.run(["docker", "exec", "-i", "web_ttapi_real_db", "sh", "-c",
                          'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -F" "'],
                         input=sql, capture_output=True, text=True, check=True).stdout
    return {c: int(n) for c, n in (l.split() for l in out.split("\n") if l.strip())}


def zip_trips(url, day):
    """Same count from a GTFS zip (calendar + calendar_dates)."""
    ds, dow = day.strftime("%Y%m%d"), day.strftime("%A").lower()
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "g.zip")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 etr-devsite-coverage"})
        with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        z = zipfile.ZipFile(path)
        names = set(z.namelist())
        rows = lambda n: csv.DictReader(io.TextIOWrapper(z.open(n), encoding="utf-8-sig"))
        if "frequencies.txt" in names and len(z.read("frequencies.txt").splitlines()) > 1:
            return None  # frequency-based trips would be undercounted
        act = set()
        if "calendar.txt" in names:
            for r in rows("calendar.txt"):
                if r[dow].strip() == "1" and r["start_date"] <= ds <= r["end_date"]:
                    act.add(r["service_id"])
        if "calendar_dates.txt" in names:
            for r in rows("calendar_dates.txt"):
                if r["date"] == ds:
                    (act.add if r["exception_type"].strip() == "1" else act.discard)(r["service_id"])
        return sum(1 for r in rows("trips.txt") if r["service_id"] in act)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode("utf-8")


def etr():
    feeds = yaml.safe_load(open(ETR_YAML))["feeds"]
    rows = []
    for code, f in feeds.items():
        desc = f.get("description", "")
        m = re.match(r"^(.*?),\s*(%s),\s*Canada" % "|".join(PROVINCES), desc)
        if not m:
            sys.exit(f"{code}: can't find the province in {desc!r}")
        area = m.group(1)
        if code == "ets":
            area = "Edmonton, St. Albert, Strathcona County, Spruce Grove, Fort Saskatchewan, Beaumont, Leduc"
        rows.append({"code": code, "name": f["name"], "area": area, "region": m.group(2),
                     "live": bool((f.get("gtfs") or {}).get("rtTripUpdates"))})
    return rows


def upstream():
    lib, static = {}, {}
    for block in re.findall(r"```yaml\n(.*?)```", get(UP_LIB), re.S):
        for code, f in ((yaml.safe_load(block) or {}).get("feeds") or {}).items():
            lib[code] = "onebusaway" in f or bool((f.get("gtfs") or {}).get("rtTripUpdates"))
            static[code] = ((f.get("gtfs") or {}).get("static") or {}).get("url")
    rows = []
    for f in json.loads(get(UP_FEEDS)):
        desc = f.get("description", "")
        parts = [p.strip() for p in desc.split(",")]
        region = parts[-1] if len(parts) > 1 else ""
        if region in ("USA", "Texas", "California") or f["code"] in ("amtrak", "wmata"):
            region = "United States"
        area = ", ".join(p for p in parts[:-1] if p not in ("USA",)) if len(parts) > 1 else desc
        # Upstream's descriptions aren't uniform; these read badly when split.
        fix = {"st": ("Puget Sound region, Washington", "United States"),
               "amtrak": ("Nationwide", "United States"),
               "wmata": ("Washington, D.C.", "United States")}
        if f["code"] in fix:
            area, region = fix[f["code"]]
        elif area in ("San Diego", "Houston"):
            area += ", California" if area == "San Diego" else ", Texas"
        row = {"code": f["code"], "name": f["name"], "area": area or desc, "region": region,
               "live": lib.get(f["code"])}
        if region == "Canada":
            row["province"] = TJ_PROVINCE.get(f["code"], "Canada")
            row["static"] = static.get(f["code"])
        rows.append(row)
    return rows


def main():
    day = trips_day()
    data = {"checked": dt.date.today().isoformat(), "trips_day": day.isoformat(),
            "etr": etr(), "upstream": upstream()}
    counts = etr_trips(day)
    for r in data["etr"]:
        r["weekday_trips"] = counts.get(r["code"])
    for r in data["upstream"]:
        if r["region"] != "Canada":
            continue
        # Same agency file as ETR's copy: reuse that count (ETS, TransLink, Winnipeg).
        if r["code"] in counts:
            r["weekday_trips"] = counts[r["code"]]
        elif r.get("static"):
            print(f"counting {r['code']} from {r['static']}", flush=True)
            r["weekday_trips"] = zip_trips(r["static"], day)
        r.pop("static", None)
    with open(OUT + ".tmp", "w") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(OUT + ".tmp", OUT)
    for k in ("etr", "upstream"):
        n = len(data[k]); live = sum(1 for r in data[k] if r["live"])
        unknown = [r["code"] for r in data[k] if r["live"] is None]
        print(f"{k}: {n} feeds, {live} live" + (f", live unknown: {unknown}" if unknown else ""))


if __name__ == "__main__":
    main()
