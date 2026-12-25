"""Interpret only individual measured flat track races from WA meet days."""
import re
from datetime import date, datetime
from collections import Counter

from .utils import (Performance, excluded_event, normalize_distance, parse_time,
                    require, normalize_season, MARATHON)


def discipline(race):
    title = race["disciplineName"]
    if race["context"]["isRelay"] or excluded_event(title):
        return None
    sex, _, label = title.partition(" ")
    # The track/field calendar category alone cannot exclude a road mile at a mixed meet.
    label = label.removesuffix(" Short Track").replace(",", "")
    code = race["code"].removesuffix("sh")
    if not re.fullmatch(r"\d+(?:\.\d+)?(?:y|K)?|(?:\d+)?MILE", code):
        return None
    if not re.fullmatch(r"(\d+(?:\.\d+)? (?:Metres|Yards|Miles?)|Mile|One Mile|Two Miles)", label):
        return None
    distance = normalize_distance(label)
    expected = normalize_distance(code.replace("MILE", " Miles").strip() if code.endswith("MILE")
                                  and code != "MILE" else "Mile" if code == "MILE" else
                                  code[:-1]+" yards" if code.endswith("y") else
                                  code if code.endswith("K") else code+" m")
    require(distance == expected, f"Inconsistent distance {code} / {title}")
    if distance > MARATHON:
        return None
    return {"Men's": "M", "Women's": "F"}.get(sex, "unknown"), distance


def event_day(doc, view):
    require(view["meet"] == doc["Id"], "Wrong meet ID")
    labels = {str(d["value"]): d["label"] for d in view["dayOptions"]}
    raw = labels[str(view["selectedDay"])]
    day = datetime.strptime(raw, "%d %b %Y").date()
    require(date.fromisoformat(doc["ISOStartDate"]) <= day <= date.fromisoformat(doc["ISOEndDate"]),
            "Event day outside meet")
    require(day <= date.today(), "Future result")
    return day


def parse(pages):
    docs = {r["Id"]: r for k, data in pages.items() if k.startswith("calendar/")
            for r in data["documents"]}
    records, source, excluded = [], {}, Counter()
    people, days, sex_by_id = set(), set(), {}
    count = 0
    for key, view in sorted(pages.items()):
        if not key.startswith("meet/"):
            continue
        meet, no = key.split("/")[1:]
        doc = docs[meet]
        require(str(view["selectedDay"]) == no and view["header"]["name"] == doc["Name"],
                "Wrong meet or day")
        day = event_day(doc, view)
        require((meet, day) not in days, "Repeated day")
        days.add((meet, day))
        venue = doc["Venue"]
        environment = {"true":"indoor", "false":"outdoor"}.get(str(venue["Indoor"]).lower())
        track = any(c["Label"] == "Track and Field" for c in doc["CompetitionDisciplineCategories"])
        level = "elite" if doc["Name"] in {"The XXVII Olympic Games",
                                          "World Athletics Ultimate Championship"} else "unknown"
        for race in view["races"]:
            event = discipline(race)
            for row in race["rows"]:
                count += 1
                aid = str(row["athleteId"] or "")
                if aid.isdecimal() and int(aid) > 0 and not race["context"]["isRelay"]:
                    people.add(aid)
                if not track or not environment or not event:
                    excluded["other or unverified event"] += 1
                    continue
                if not aid.isdecimal() or int(aid) <= 0:
                    excluded["missing athlete ID"] += 1
                    continue
                if day.year < 2000:
                    excluded["pre-2000"] += 1
                    continue
                if str(row["rank"]).strip().upper() in {"DQ", "DNS", "DNF", "DSQ", "NM"}:
                    excluded["invalid status"] += 1
                    continue
                try:
                    mark = parse_time(row["result"])
                except ValueError:
                    excluded["non-finish or uninterpretable mark"] += 1
                    continue
                sex, distance = event
                if sex != "unknown":
                    require(sex_by_id.setdefault(aid, sex) == sex, f"Sex conflict for {aid}")
                rid = f"{meet}/{no}/{row['id']}"
                require(rid not in source, "Duplicate result locator")
                source[rid] = [key, race["disciplineId"], race["disciplineName"], race["roundLabel"],
                               race["heatNumber"], row["result"], row["wind"] or race["unitWind"]]
                records.append(Performance(aid, sex, level, distance, mark, environment, day,
                                           normalize_season(day=day), day.year, rid, meet,
                                           f"{no}/{race['id']}"))
    require(len(records)+sum(excluded.values()) == count, "Count mismatch")
    return records, source, dict(raw_rows=count, raw_ids=len(people), exclusions=dict(excluded),
                                 days=len(days), meets=len({m for m,d in days}))
