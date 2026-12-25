"""Public World Athletics calendar and meet-day records. No login or keys."""
from __future__ import annotations

import gzip
import hashlib
import http.client
import io
import json
import logging
import re
import sqlite3
import time
import zlib
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

from .utils import require

ORIGIN = "https://www.worldathletics.org/en/"
RESULTS = ORIGIN + "competitions/calendar-results/results/"
CALENDAR = ORIGIN + "api/competitions?"
PAGE_SIZE = 50
LIMIT = 32 * 1024 * 1024
SOURCE = "world_athletics"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def subset(obj, *fields):
    return {key: obj[key] for key in fields}


def calendar_page(raw):
    obj = json.loads(raw)
    docs = []
    for row in obj["documents"]:
        doc = subset(row, "Id", "Name", "ISOStartDate", "ISOEndDate", "HasResults",
                     "AreaCode", "CompetitionDisciplineCategories")
        require(str(doc["Id"]).isdecimal() and doc["HasResults"] is True, "Unexpected calendar item")
        doc["Venue"] = subset(row["Venue"], "Indoor", "DisplayName", "CountryCode")
        doc["Disciplines"] = [d["Code"] for d in row.get("Disciplines") or ()]
        docs.append(doc)
    return {"count": obj["count"], "documents": docs}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected redirect. Check access and source URLs.")


class Access:
    """One serial budget for calendar pages, meet days and retries."""
    def __init__(self, maximum, delay):
        require(maximum > 0 and 3 <= delay <= 3600, "Use a positive request budget and >= 3 s delay")
        self.remaining = maximum
        self.delay = delay
        self.requests = self.received = 0
        self.next_at = 0
        self.opener = build_opener(NoRedirect)

    def wait(self, label):
        require(self.remaining, "Request budget reached. Run the same command to resume.")
        time.sleep(max(0, self.next_at - time.monotonic()))
        self.remaining -= 1
        self.requests += 1
        self.next_at = time.monotonic() + self.delay
        logging.info("Request %s: %s", self.requests, label)

    def get(self, url, action=None, args=None):
        for attempt in range(3):
            self.wait(url)
            try:
                request = Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "RunningData/1.4 (authorized research)"})
                if action:
                    request.data = json.dumps(args, separators=(",", ":")).encode()
                    request.add_header("Content-Type", "text/plain;charset=UTF-8")
                    request.add_header("Next-Action", action)
                    request.add_header("Accept", "text/x-component")
                    request.add_header("Origin", "https://www.worldathletics.org")
                with self.opener.open(request, timeout=45) as response:
                    if action:
                        require(response.headers.get_content_type() == "text/x-component",
                                "Unexpected response. Check the public WA action version.")
                    raw = response.read(LIMIT + 1)
                    self.received += len(raw)
                    require(response.status == 200 and 0 < len(raw) <= LIMIT, "Unexpected response")
                    if response.headers.get("Content-Encoding") == "gzip":
                        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
                            raw = compressed.read(LIMIT + 1)
                        require(len(raw) <= LIMIT, "Oversized page")
                    return raw
            except HTTPError as e:
                if e.code not in (408, 500, 502, 503, 504) or attempt == 2 or e.headers.get("Retry-After"):
                    raise
            except (URLError, TimeoutError, ConnectionError, http.client.IncompleteRead, EOFError):
                if attempt == 2:
                    raise
            time.sleep(5 * 2**attempt)


class Archive:
    """Content-addressed original race fields and restartable page checkpoints."""
    def __init__(self, root, access=None, refresh=None):
        folder = Path(root) / "raw_data" / SOURCE
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "results.sqlite3"
        require(not path.is_symlink(), "Use a physical WA archive")
        self.access = access
        self.refresh = refresh
        self.db = sqlite3.connect(path.as_uri() + ("?mode=rwc" if access else "?mode=ro"), uri=True)
        if access:
            self.db.executescript("""
              CREATE TABLE IF NOT EXISTS pages(
                hash TEXT PRIMARY KEY, content BLOB NOT NULL);
              CREATE TABLE IF NOT EXISTS receipts(
                key TEXT, hash TEXT, url TEXT, retrieved TEXT, original_sha256 TEXT, bytes INTEGER,
                PRIMARY KEY (key, hash));
            """)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def load(self, key, fingerprint):
        item = self.db.execute("SELECT content FROM pages JOIN receipts USING(hash) WHERE key=? AND hash=?",
                               (key, fingerprint)).fetchone()
        require(item, f"Missing original page {key}")
        raw = zlib.decompress(item[0])
        require(digest(raw) == fingerprint, f"Corrupt original page {key}")
        return json.loads(raw)

    def page(self, key, url, decode, fetch=None):
        saved = self.db.execute("SELECT hash,retrieved FROM receipts WHERE key=? ORDER BY retrieved DESC LIMIT 1",
                                (key,)).fetchone()
        if saved and (not self.refresh or saved[1][:10] >= self.refresh):
            return saved[0], self.load(key, saved[0])
        require(self.access, f"No cached response for {key}")
        raw = fetch() if fetch else self.access.get(url)
        obj = decode(raw)
        # Retain the supplied fields needed to reprocess results. Drop names of
        # athletes, birth data, contact lists, unrelated page markup and images.
        data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        fingerprint = digest(data)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO pages VALUES (?,?)", (fingerprint, zlib.compress(data)))
            self.db.execute("INSERT OR REPLACE INTO receipts VALUES (?,?,?,?,?,?)",
                            (key, fingerprint, url, datetime.now(timezone.utc).isoformat(), digest(raw), len(raw)))
        return fingerprint, obj

    def calendar(self, start, end, offset):
        key = f"calendar/{start}/{end}/{offset}"
        url = CALENDAR + urlencode(dict(toggle="results", today=date.today(), top=PAGE_SIZE,
                                       skip=offset, **{"from": start, "to": end}))
        def decode(raw):
            page = calendar_page(raw)
            require(len(page["documents"]) == min(PAGE_SIZE, max(0, page["count"]-offset)),
                    "Unexpected calendar pagination")
            return page
        sha, data = self.page(key, url, decode)
        return key, sha, data

    def meet(self, meet_id, day="1"):
        require(re.fullmatch(r"\d+", meet_id) and re.fullmatch(r"\d+", day), "Invalid meet/day")
        key = f"meet/{meet_id}/{day}"
        url = RESULTS + meet_id
        if day != "1":
            url += "?day=" + day
        sha, obj = self.page(key, url, lambda raw: meet_page(raw, meet_id, day),
                             None if day == "1" else lambda: self.access.get(
                                 RESULTS + meet_id, DAY_ACTION, [int(meet_id), int(day)]))
        require(obj["meet"] == meet_id and str(obj["selectedDay"]) == day, "Wrong day returned")
        return key, sha, obj


    def list_page(self, year, page):
        # Diagnostic only. The default list has a cutoff and one best per athlete.
        url = ORIGIN + "stats/top-lists"
        key = f"list/{year}/10229684/{page}"
        filters = dict(mode="season", season=str(year), disciplineId="10229684",
                       areaScope="world", regionCode="", ageCategory="senior",
                       timing="automatic", windReading="regular", bestResultsOnly=True,
                       limitByCountry="all", page=page, pageSize=50, startDate="", endDate="")
        sha, obj = self.page(key, url, lambda raw: list_data(raw, year, page),
                             lambda: self.access.get(url, LIST_ACTION, [filters]))
        return key, sha, obj


# Public page controls getCompetitionResultsView and getTopListsData.
# These read-only dispatch identifiers can change on deployment. Stop on drift.
DAY_ACTION = "6021c99452a685fed01930ca60600d01c09ef50c5e"
LIST_ACTION = "40f6bb979f63572060652850073494dd2fe33c5e03"


def list_data(raw, year, page):
    payload = [json.loads(line.partition(":")[2]) for line in raw.decode().splitlines()
               if re.match(r'^[0-9a-f]+:\{', line) and '"pagination":' in line]
    require(len(payload) == 1, "Unexpected annual list response")
    pagination, data = payload[0]["pagination"], payload[0]["data"]
    rows = data["results"]
    require(pagination["page"] == page and pagination["pageSize"] == PAGE_SIZE and
            len(rows) == min(PAGE_SIZE, pagination["totalItems"] - (page-1)*PAGE_SIZE),
            "Wrong annual page")
    require(all(r["ISODate"].startswith(str(year)+"-") for r in rows), "Unexpected list year")
    return dict(pagination=pagination, limit=data["listLimitPerformance"],
                rows=[dict(athleteId=r["athlete"]["id"], **subset(r, "position", "result",
                           "ISODate", "venue", "environment", "wind", "race")) for r in rows])


def first_view(raw, meet_id):
    # Structured page data is split across scripts. Decode only JSON, never run page code.
    chunks = re.findall(r'<script[^>]*>self\.__next_f\.push\((\[1,.*?\])\)</script>',
                        raw.decode(), re.S)
    stream = "".join(json.loads(chunk)[1] for chunk in chunks)
    for line in stream.splitlines():
        if '"initialView":' not in line:
            continue
        pending = [json.loads(line.partition(":")[2])]
        while pending:
            node = pending.pop()
            if isinstance(node, dict):
                if "initialView" in node and str(node.get("competitionId")) == meet_id:
                    return node["initialView"]
                pending.extend(node.values())
            elif isinstance(node, list):
                pending.extend(node)
    raise ValueError(f"No recognized results for {meet_id}")


def meet_page(raw, meet_id, day):
    if day == "1":
        view = first_view(raw, meet_id)
    else:
        candidates = [json.loads(s.partition(":")[2]) for s in raw.decode().splitlines()
                      if re.match(r'^[0-9a-f]+:\{', s) and '"selectedDay":' in s]
        require(len(candidates) == 1, "Unexpected day data")
        view = candidates[0]
    require(view and str(view["selectedDay"]) == day, f"{meet_id}: wrong meet day {day}")
    obj = dict(meet=meet_id, **subset(view, "header", "selectedDay", "dayOptions"), races=[])
    for group in view["groups"]:
        for event in group["disciplines"]:
            for race in event["races"]:
                item = dict(code=event["code"], disciplineId=event["id"], group=group["id"],
                            **subset(race, "id", "roundLabel", "heatNumber", "disciplineName",
                                     "unitWind", "context"), rows=[])
                for r in race["rows"]:
                    athlete = r.get("athlete") or {}
                    athlete_id = athlete.get("id")
                    url = athlete.get("url")
                    if athlete_id and url:
                        match = re.search(r"[-/](\d+)/?$", url)
                        require(match and match[1] == str(athlete_id), "Athlete profile ID mismatch")
                    item["rows"].append(dict(athleteId=athlete_id,
                                             **subset(r, "id", "rank", "result", "wind",
                                                      "qualified", "combinedPoints")))
                obj["races"].append(item)
    return obj
