"""Collect all-language GitHub Trending lists and recover missing calendar days."""

import calendar
import datetime as dt
import json
import re
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

ARCHIVE = "antonkomarev/github-trending-archive"
PERIODS = {"monthly": "this month", "daily": "today"}
PAGES = {key: "https://github.com/trending?since=" + key for key in PERIODS}
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")


def validate(names):
    if not isinstance(names, list) or not 1 <= len(names) <= 100:
        raise ValueError("missing or oversized Trending list")
    if any(not isinstance(s, str) or not SLUG.fullmatch(s) or s.split("/")[1] in (".", "..") for s in names):
        raise ValueError("invalid repository name")
    if len({s.lower() for s in names}) != len(names):
        raise ValueError("duplicate repository in Trending list")


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.article = None
        self.heading = False
        self.in_title = False
        self.title = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "article" and "Box-row" in (attrs.get("class") or "").split():
            if self.article is not None:
                raise ValueError("unfinished Trending row")
            self.article = {"repo": None, "text": []}
        if self.article is not None:
            if tag == "h2":
                self.heading = True
            if self.heading and tag == "a":
                href = attrs.get("href") or ""
                if self.article["repo"] or not href.startswith("/"):
                    raise ValueError("unexpected Trending link")
                self.article["repo"] = href[1:]

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.article is not None:
            self.article["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "h2":
            self.heading = False
        if tag == "article" and self.article is not None:
            self.rows.append(self.article)
            self.article = None
            self.heading = False


def parse(html, period):
    page = Page()
    page.feed(html)
    page.close()
    title = " ".join(page.title.lower().split())
    if page.article is not None or not title.startswith("trending repositories on github " + PERIODS[period]):
        raise ValueError("incomplete page or incorrect Trending period")
    validate([row["repo"] for row in page.rows])
    result = []
    for rank, row in enumerate(page.rows, 1):
        text = " ".join(" ".join(row["text"]).split())
        match = re.search(r"\b(\d[\d,]*) stars? " + PERIODS[period] + r"$", text, re.I)
        stars = int(match[1].replace(",", "")) if match else None
        result.append(dict(repo=row["repo"], rank=rank, stars=stars))
    return result


def dates(month, today):
    first = dt.date.fromisoformat(month + "-01")
    if first.strftime("%Y-%m") != month or first > today:
        raise ValueError("Expected a current or past month in YYYY-MM format")
    end = min(today, first.replace(day=calendar.monthrange(first.year, first.month)[1]))
    return [first.replace(day=i).isoformat() for i in range(1, end.day + 1)]


def store(db, day, period, source, rows, stamp):
    with db:
        inserted = db.execute(
            "INSERT OR IGNORE INTO trends VALUES(?,?,?,?,?)", (day, period, source, stamp, json.dumps(rows))
        )
        if not inserted.rowcount:
            return
        for row in rows:
            slug = row["repo"].lower()
            old = db.execute("SELECT origins FROM repos WHERE slug=?", (slug,)).fetchone()
            origins = set(json.loads(old[0])) if old else set()
            origins.add("github-trending-" + period)
            db.execute(
                """INSERT INTO repos(slug,origins) VALUES(?,?)
                ON CONFLICT(slug) DO UPDATE SET origins=excluded.origins""",
                (slug, json.dumps(sorted(origins))),
            )


def collect(db, get, stamp, month=None):
    today = dt.datetime.fromisoformat(stamp).astimezone(dt.timezone.utc).date()
    day = today.isoformat()
    target = month or day[:7]
    wanted = dates(target, today)
    existing = {tuple(r) for r in db.execute("SELECT day,period FROM trends")}
    errors = []
    if target == day[:7]:
        for period, address in PAGES.items():
            if (day, period) in existing:
                continue
            try:
                rows = parse(get(address, True, 2_000_000), period)
                store(db, day, period, address, rows, stamp)
                existing.add((day, period))
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append([period, str(exc)])
    # Close a previous calendar month when a regular crawl crosses the month boundary.
    if month is None:
        previous = (today.replace(day=1) - dt.timedelta(days=1)).isoformat()[:7]
        if any(d.startswith(previous) for d, _ in existing):
            wanted = dates(previous, today) + wanted
    missing = [d for d in wanted if (d, "daily") not in existing]
    if missing:
        try:
            revision = get(f"https://api.github.com/repos/{ARCHIVE}/commits/HEAD")["sha"]
            if not re.fullmatch("[0-9a-f]{40}", revision):
                raise ValueError("invalid archive revision")
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            errors.append(["daily archive", str(exc)])
        else:

            def read(d):
                path = f"archive/repository/{d[:4]}/{d}/%28null%29.json"
                try:
                    raw = get(f"https://raw.githubusercontent.com/{ARCHIVE}/{revision}/{path}", True, 32_768)
                    data = json.loads(raw)
                    if data["date"] != d or data["language"] is not None:
                        raise ValueError("wrong day or language")
                    validate(data["list"])
                    entries = [dict(repo=s, rank=i, stars=None) for i, s in enumerate(data["list"], 1)]
                    return f"https://github.com/{ARCHIVE}/blob/{revision}/{path}", entries
                except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                    return None, str(exc)

            with ThreadPoolExecutor(4) as pool:
                for d, (source, items) in zip(missing, pool.map(read, missing)):
                    if source:
                        store(db, d, "daily", source, items, stamp)
                    else:
                        errors.append([d, items])
    info = snapshot(db, stamp)
    report = dict(month=target, errors=errors, coverage=info.get(target, {}).get("coverage", {}))
    print(json.dumps(report), flush=True)
    return report


def snapshot(db, stamp):
    today = dt.datetime.fromisoformat(stamp).astimezone(dt.timezone.utc).date()
    months = {}
    inspection = {
        slug.lower(): "unavailable" if error else "inspected" if checked else "queued"
        for slug, checked, error in db.execute(
            "SELECT slug,checked,error FROM repos WHERE origins LIKE '%github-trending-%'"
        )
    }
    for day, period, source, observed, items in db.execute(
        "SELECT day,period,source,observed,items FROM trends ORDER BY day DESC,period DESC"
    ):
        batch = months.setdefault(day[:7], dict(daily={}, monthly={}))
        batch[period][day] = dict(source=source, observed=observed, rows=json.loads(items))
    for month, batch in months.items():
        expected = dates(month, max(today, dt.date.fromisoformat(month + "-01")))
        repos = {item["repo"].lower() for p in PERIODS for s in batch[p].values() for item in s["rows"]}
        batch["inspection"] = {slug: inspection.get(slug, "queued") for slug in sorted(repos)}
        batch["coverage"] = dict(
            days=len(batch["daily"]),
            expected=len(expected),
            missing=[d for d in expected if d not in batch["daily"]],
            monthly_dates=list(batch["monthly"]),
            repositories=len(repos),
        )
    return months


def priority(db):
    """Newest month first, with each month's rankings ahead of its daily entries."""
    result = {}
    for row in db.execute("SELECT items FROM trends ORDER BY substr(day,1,7) DESC, period DESC, day DESC"):
        for item in json.loads(row[0]):
            result.setdefault(item["repo"].lower(), len(result))
    return result
