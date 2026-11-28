"""Scraper for Hidroelectrica - Sucursala Hidrocentrale Cluj (CIF 13346961).

Source: the public announcements page of Hidroelectrica, which lists the
recruitment contests of ALL branches. We keep only the SH Cluj contests.
"""

import html
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

CIF = "13346961"
COMPANY = (
    "SOCIETATEA DE PRODUCERE A ENERGIEI ELECTRICE IN HIDROCENTRALE "
    "”HIDROELECTRICA” SA BUCURESTI SUCURSALA HIDROCENTRALE CLUJ"
)
BASE_URL = "https://www.hidroelectrica.ro"
LIST_URL = BASE_URL + "/announcement"
UPLOAD_URL = "https://api.peviitor.ro/v1/scraper/jobs/upload/"
USER_AGENT = "hidroelectrica-sh-cluj-python-scraper"

LINK_RE = re.compile(r'<a[^>]+href="(/announcement/[0-9a-f-]+)"[^>]*>(.*?)</a>', re.S)
DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
# no \b here: "_" counts as a word character, and titles like "..._SH Cluj_04.08.2026" exist
CLUJ_RE = re.compile(r"(?<![A-Za-z])SH[\s_.]*CLUJ(?![A-Za-z])", re.I)
# "1 post de MASINIST TURBINE la CHE GILAU II/..." -> ("MASINIST TURBINE", "CHE GILAU II")
# the work point stops at "/", ",", "_" or at " si 1 post..." (a second position)
POST_RE = re.compile(
    r"\d+\s+post(?:uri)?\s+de\s+(.+?)\s+la\s+((?:(?!\s+si\s+\d)[^/,_])+)", re.I
)
# "2 programe internship, mașinist turbine la CHE Lugașu/..."
# "INTERNSHIP program inginer (funcție asimilată) la Biroul ..."
INTERNSHIP_RE = re.compile(
    r"(?:internship\s+programe?\s+|programe?\s+internship,?\s+|internship,?\s+)"
    r"(.+?)\s+la\s+([^/,_;(]+)",
    re.I,
)

# Announcement types that are real job openings (checked on the normalized title)
JOB_AD_PREFIXES = (
    "anunt concurs",
    "anunt organizare proba practica",
    "anunt proba practica",
)

# Work point (normalized, lowercase, no diacritics) -> locality.
# Only VERIFIED places go here. An unknown work point stops the job from being
# uploaded and makes the run fail, so a human can check it and add it.
WORKPLACE_LOCALITIES = {
    "che gilau": "Gilău",
    "serviciul": "Cluj-Napoca",  # departments at the branch HQ, str. Taberei 1
    "biroul": "Cluj-Napoca",
}

# Words written without diacritics in the titles -> correct spelling
WORD_FIXES = {
    "masinist": "mașinist",
    "sef": "șef",
    "tura": "tură",
    "instalatii": "instalații",
    "inst.": "instalații",
    "hidrotehnice": "hidrotehnice",
    "camera": "cameră",
    "comanda": "comandă",
    "functie": "funcție",
    "asimilata": "asimilată",
    "electrician": "electrician",
}

# Fixed-date public holidays in Romania (month, day). Easter/Pentecost are not included.
PUBLIC_HOLIDAYS = {
    (1, 1),
    (1, 2),
    (1, 6),
    (1, 7),
    (1, 24),
    (5, 1),
    (6, 1),
    (8, 15),
    (11, 30),
    (12, 1),
    (12, 25),
    (12, 26),
}


def fetch_html(url):
    """Download a page and return its HTML as text."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.read().decode("utf-8")


def clean_text(text):
    """Remove tags, decode HTML entities and collapse whitespace."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def normalize(text):
    """'Anunț CONCURS' -> 'anunt concurs' (lowercase, no diacritics)."""
    text = text.replace("ș", "s").replace("ş", "s").replace("ț", "t").replace("ţ", "t")
    text = text.replace("Ș", "S").replace("Ş", "S").replace("Ț", "T").replace("Ţ", "T")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def find_announcements(page_html):
    """Return the announcements as [{'url', 'title'}], without duplicates."""
    seen = set()
    announcements = []
    for path, raw_title in LINK_RE.findall(page_html):
        title = clean_text(raw_title)
        if path in seen or not title:
            continue
        seen.add(path)
        announcements.append({"url": BASE_URL + path, "title": title})
    return announcements


def is_job_ad(title):
    """True for contest / practical test / internship selection announcements."""
    text = normalize(title)
    if text.startswith(JOB_AD_PREFIXES):
        return True
    return text.startswith("anunt interviu") and "internship" in text


def is_cluj(title):
    """True if the announcement belongs to the Cluj branch (SH Cluj)."""
    return bool(CLUJ_RE.search(title))


def contest_date(title):
    """The contest date is the last dd.mm.yyyy in the title."""
    found = DATE_RE.findall(title)
    if not found:
        return None
    day, month, year = found[-1]
    return date(int(year), int(month), int(day))


def is_working_day(day):
    return day.weekday() < 5 and (day.month, day.day) not in PUBLIC_HOLIDAYS


def registration_deadline(contest_day):
    """Applications close 2 working days before the contest."""
    day = contest_day
    working_days = 0
    while working_days < 2:
        day -= timedelta(days=1)
        if is_working_day(day):
            working_days += 1
    return day


def is_open(title, today):
    """True while candidates can still apply."""
    contest_day = contest_date(title)
    return contest_day is not None and today <= registration_deadline(contest_day)


def fix_words(text):
    """'MASINIST TURBINE' -> 'Mașinist turbine'."""
    words = [WORD_FIXES.get(word, word) for word in text.lower().split()]
    sentence = " ".join(words)
    return sentence[:1].upper() + sentence[1:]


def parse_positions(title):
    """Return [(job title, work point)] found in the announcement title."""
    text = title  # keep "_": some titles use it as a separator
    is_internship = "internship" in normalize(text)
    pattern = INTERNSHIP_RE if is_internship else POST_RE
    positions = []
    for job_name, workplace in pattern.findall(text):
        job_name = re.sub(r"\(.*?\)", "", job_name).strip(" ,")
        name = fix_words(job_name)
        if is_internship:
            name = "Internship " + name[:1].lower() + name[1:]
        positions.append((name, workplace.strip()))
    return positions


def find_locality(workplace):
    """'CHE GILAU II' -> 'Gilău', or None if the work point is not verified."""
    text = normalize(workplace)
    for key, locality in WORKPLACE_LOCALITIES.items():
        if text.startswith(key):
            return locality
    return None


def build_job(announcement):
    """Convert one announcement into the peviitor format.

    Returns (job, unknown_workplaces). The job is None if a work point is unknown.
    """
    positions = parse_positions(announcement["title"])
    if not positions:
        return None, ["(no position found in title)"]

    titles, localities, unknown = [], [], []
    for name, workplace in positions:
        locality = find_locality(workplace)
        if locality is None:
            unknown.append(workplace)
            continue
        if name not in titles:
            titles.append(name)
        if locality not in localities:
            localities.append(locality)
    if unknown:
        return None, unknown

    job = {
        "url": announcement["url"],
        "title": ", ".join(titles),
        "company": COMPANY,
        "cif": CIF,
        "location": localities,
        "workmode": "on-site",
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "scraped",
    }
    return job, []


def upload(jobs):
    """Send the jobs to peviitor and return the API's answer."""
    body = json.dumps(jobs, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        UPLOAD_URL,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    return urllib.request.urlopen(request, timeout=60).read().decode("utf-8")


def main():
    today = date.today()
    try:
        page_html = fetch_html(LIST_URL)
    except urllib.error.HTTPError as error:
        # the site answered, but with an error code (403, 500, ...)
        print("ERROR: the site answered with HTTP", error.code, "for", LIST_URL)
        sys.exit(1)
    except (urllib.error.URLError, TimeoutError) as error:
        # no answer at all: timeout, connection refused, DNS problem
        print("ERROR: could not reach", LIST_URL, "-", error)
        print(
            "   The site may not answer requests from GitHub Actions servers (outside Romania)."
        )
        print("   Run the scraper locally instead: python scraper.py --upload")
        sys.exit(1)

    announcements = find_announcements(page_html)
    if not announcements:
        print("ERROR: no announcements found - the page layout may have changed.")
        sys.exit(1)

    open_ads = [
        ad
        for ad in announcements
        if is_cluj(ad["title"])
        and is_job_ad(ad["title"])
        and is_open(ad["title"], today)
    ]
    print(
        "Announcements:", len(announcements), "| Open SH Cluj job ads:", len(open_ads)
    )

    peviitor_jobs, problems = [], []
    for ad in open_ads:
        job, unknown = build_job(ad)
        if job:
            peviitor_jobs.append(job)
        else:
            problems.append((ad, unknown))
            print("UNKNOWN WORK POINT:", unknown, "->", ad["url"])
            print("   ", ad["title"])

    print(json.dumps(peviitor_jobs, indent=2, ensure_ascii=False))

    if "--upload" in sys.argv:
        if peviitor_jobs:
            print("Uploading...")
            try:
                print(upload(peviitor_jobs))
            except urllib.error.HTTPError as error:
                print("ERROR: peviitor API answered with HTTP", error.code)
                print("   ", error.read().decode("utf-8", errors="replace"))
                sys.exit(1)
            except (urllib.error.URLError, TimeoutError) as error:
                print("ERROR: could not reach the peviitor API -", error)
                sys.exit(1)
        else:
            print("No valid jobs - nothing to upload.")
    else:
        print("DRY RUN - nothing was sent. Run with --upload to send the jobs.")

    if problems:
        print(
            "FAILED: add the work points above to WORKPLACE_LOCALITIES after checking them."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
