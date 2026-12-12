
import os
import re
import json
import socket
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape

# ==================================================
# TELEGRAM CONFIGURATION
# ==================================================

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

IST = timezone(timedelta(hours=5, minutes=30))
YOUTH_API = "https://mcp.youth4work.com/api/v1/public/tools"

# ==================================================
# GOVERNMENT JOB SEARCHES
# ==================================================

GOVERNMENT_SEARCHES = [
    "site:upsc.gov.in recruitment notification",
    "site:ssc.gov.in recruitment vacancy",
    "site:ibps.in recruitment notification",
    "site:rrbcdg.gov.in recruitment notification",
    "site:tgpsc.gov.in recruitment notification",
    "site:telangana.gov.in recruitment notification",
    "site:tspsc.gov.in recruitment notification",
    "site:gov.in Telangana recruitment BTech ECE",
    "site:nic.in government recruitment notification India",
]

GOVERNMENT_PORTALS = [
    ("UPSC", "https://upsc.gov.in/"),
    ("SSC", "https://ssc.gov.in/"),
    ("IBPS", "https://www.ibps.in/"),
    ("Railway Recruitment", "https://www.rrbcdg.gov.in/"),
    ("Telangana PSC", "https://www.tgpsc.gov.in/"),
    ("Telangana Government", "https://www.telangana.gov.in/"),
]

# Official government domains only.
ALLOWED_GOV_DOMAINS = (
    ".gov.in",
    ".nic.in",
    "ibps.in",
)

# ==================================================
# SOFTWARE JOB SEARCHES
# EXPERIENCE: 0-2 YEARS
# ==================================================

SOFTWARE_SEARCHES = [
    ("software developer fresher Hyderabad", "full-time"),
    ("software engineer 0-2 years Hyderabad", "full-time"),
    ("graduate engineer trainee Hyderabad", "full-time"),
    ("software testing QA 0-2 years Hyderabad", "full-time"),
    ("technical support fresher Hyderabad", "full-time"),
    ("software developer fresher India", "full-time"),
    ("off campus software engineer India", "full-time"),
    ("junior developer 0-2 years India", "full-time"),
    ("software developer work from home India", "work-from-home"),
]

SOFTWARE_SOURCES = [
    ("FetchJobs", "https://fetchjobs.in/fresher-jobs"),
    ("FreshersOrbit", "https://www.freshersorbit.com/"),
]

# ==================================================
# COMMON HELPERS
# ==================================================

def clean_text(value):
    value = unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def http_request(url, data=None, headers=None, timeout=25):
    request = urllib.request.Request(
        url,
        data=data,
        headers=headers or {
            "User-Agent": "Mozilla/5.0 JobAlertBot/1.0"
        },
    )

    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def resolve_url(url):
    """Follow redirects and return the final destination URL."""
    if not url or not url.startswith(("http://", "https://")):
        return ""

    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 JobAlertBot/1.0"},
        )

        with urllib.request.urlopen(request, timeout=20) as response:
            return response.geturl()

    except Exception as error:
        print(f"URL verification failed: {error}")
        return ""


def valid_official_government_url(url):
    if not url:
        return False

    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()

        if host == "gov.in" or host == "nic.in":
            return True

        return any(
            host == domain.lstrip(".") or host.endswith(domain)
            for domain in ALLOWED_GOV_DOMAINS
        )

    except Exception:
        return False


def valid_job_url(url):
    if not url.startswith(("https://", "http://")):
        return False

    host = (urllib.parse.urlparse(url).hostname or "").lower()

    blocked = [
        "news.google.com",
        "medium.com",
        "blogspot.com",
    ]

    return not any(domain in host for domain in blocked)


def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message,
        "disable_web_page_preview": "true",
    }).encode()

    response = http_request(url, data=data, timeout=30)
    result = json.loads(response.decode())

    if not result.get("ok"):
        raise RuntimeError(f"Telegram error: {result}")


def send_message_with_entries(title, intro, entries, footer):
    limit = 3900
    message = title + "\n" + intro + "\n\n"

    footer = "\n" + footer
    available = limit - len(footer)
    included = 0

    for entry in entries:
        candidate = message + entry + "\n\n"

        if len(candidate) > available:
            break

        message = candidate
        included += 1

    if included == 0 and entries:
        remaining = max(100, available - len(message) - 10)
        message += entries[0][:remaining] + "\n\n"

    message += footer

    send_telegram(message)

    print(f"Sent: {title}. Listings: {included}")


# ==================================================
# GOVERNMENT JOB ALERTS
# ==================================================

def get_google_news_feed(query):
    params = urllib.parse.urlencode({
        "q": query,
        "hl": "en-IN",
        "gl": "IN",
        "ceid": "IN:en",
    })

    url = "https://news.google.com/rss/search?" + params

    raw = http_request(url)
    return ET.fromstring(raw)


def collect_government_jobs():
    jobs = []
    seen = set()

    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    for query in GOVERNMENT_SEARCHES:
        try:
            root = get_google_news_feed(query)

            for item in root.findall(".//item"):
                title = clean_text(item.findtext("title", ""))
                news_link = item.findtext("link", "")

                description = clean_text(
                    item.findtext("description", "")
                )

                pub_date = item.findtext("pubDate", "")

                if not title or not news_link:
                    continue

                try:
                    published = parsedate_to_datetime(pub_date)

                    if published < cutoff:
                        continue

                except (TypeError, ValueError):
                    continue

                # Resolve Google News redirect.
                # Never send the Google News URL itself.
                direct_link = resolve_url(news_link)

                if not valid_official_government_url(direct_link):
                    print(f"Skipped non-official source: {title}")
                    continue

                key = direct_link.rstrip("/").lower()

                if key in seen:
                    continue

                seen.add(key)

                source = urllib.parse.urlparse(
                    direct_link
                ).hostname or "Official government website"

                jobs.append({
                    "title": title,
                    "link": direct_link,
                    "description": description,
                    "source": source,
                    "date": published,
                })

        except Exception as error:
            print(f"Government search error: {error}")

    jobs.sort(
        key=lambda job: job["date"],
        reverse=True
    )

    return jobs


def extract_detail(description, patterns):
    for pattern in patterns:
        match = re.search(
            pattern,
            description,
            re.IGNORECASE
        )

        if match:
            return match.group(1).strip()

    return "Not available in search summary. Check official notification."


def send_government_alert():
    today = datetime.now(IST).strftime("%d %b %Y")

    jobs = collect_government_jobs()
    entries = []

    for index, job in enumerate(jobs[:8], 1):
        description = job["description"]

        eligibility = extract_detail(
            description,
            [
                r"eligibility[:\-]\s*(.{10,180})",
                r"qualification[:\-]\s*(.{10,180})",
            ]
        )

        deadline = extract_detail(
            description,
            [
                r"last date[:\-]?\s*(.{5,100})",
                r"deadline[:\-]?\s*(.{5,100})",
                r"apply before[:\-]?\s*(.{5,100})",
            ]
        )

        entries.append(
            f"{index}. {job['title']}\n"
            f"Official authority: {job['source']}\n"
            f"Published: {job['date'].astimezone(IST).strftime('%d %b %Y')}\n\n"
            f"NOTICE SUMMARY\n"
            f"{description[:400] or 'Open official notification for details.'}\n\n"
            f"ELIGIBILITY\n{eligibility}\n\n"
            f"APPLICATION DEADLINE\n{deadline}\n\n"
            f"OFFICIAL NOTIFICATION / RECRUITMENT PAGE\n"
            f"{job['link']}\n"
        )

    if not entries:
        entries.append(
            "No recent government vacancies with a verified "
            "official recruitment-domain link were found today.\n\n"
            "This does not mean there are no government vacancies. "
            "Check the official recruitment portals below."
        )

    portals = "\n".join(
        f"• {name}: {url}"
        for name, url in GOVERNMENT_PORTALS
    )

    footer = (
        "VERIFICATION:\n"
        "Only links resolving to approved official government "
        "domains are included. A verified official page does not "
        "automatically mean the vacancy is still open. Confirm "
        "the notification and application status before applying.\n\n"
        "OFFICIAL RECRUITMENT PORTALS\n"
        + portals
    )

    send_message_with_entries(
        "🏛️ GOVERNMENT JOB ALERT - INDIA",
        f"📅 {today}\n"
        "Central Government + Telangana Government\n"
        "B.Tech / ECE opportunities where eligible.",
        entries,
        footer,
    )


# ==================================================
# YOUTH4WORK JOB API
# ==================================================

def youth_api_request(endpoint, payload):
    url = f"{YOUTH_API}/{endpoint}"

    body = json.dumps(payload).encode()

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0",
    }

    raw = http_request(
        url,
        data=body,
        headers=headers,
        timeout=30
    )

    return json.loads(raw.decode())


def find_job_list(data):
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]

    if isinstance(data, dict):
        for key in ("jobs", "results", "items", "data"):
            value = data.get(key)

            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]

            if isinstance(value, dict):
                found = find_job_list(value)

                if found:
                    return found

    return []


def get_job_field(job, *names):
    for name in names:
        value = job.get(name)

        if value not in (None, "", [], {}):
            if isinstance(value, (dict, list)):
                return clean_text(
                    json.dumps(value, ensure_ascii=False)
                )

            return clean_text(value)

    return ""


def get_job_id(job):
    for key in ("job_id", "id", "jobId"):
        value = job.get(key)

        if value is not None:
            return str(value)

    return ""


def fetch_job_details(job):
    job_id = get_job_id(job)

    if not job_id:
        return job

    try:
        details = youth_api_request(
            "get_job",
            {"job_id": job_id}
        )

        if isinstance(details, dict):
            for key in ("data", "job", "result"):
                if isinstance(details.get(key), dict):
                    merged = dict(job)
                    merged.update(details[key])
                    return merged

            merged = dict(job)
            merged.update(details)
            return merged

    except Exception as error:
        print(f"Job details error for {job_id}: {error}")

    return job


# ==================================================
# STRICT 0-2 YEARS EXPERIENCE FILTER
# ==================================================

def is_fresher_job(job):
    title = get_job_field(
        job, "title", "job_title"
    ).lower()

    experience = get_job_field(
        job,
        "experience",
        "experience_required",
        "experience_level"
    ).lower()

    description = get_job_field(
        job, "description", "job_description"
    ).lower()

    combined = " ".join((title, experience, description))

    # Reject jobs requiring more than 2 years.
    exclusions = [
        "3+ years",
        "4+ years",
        "5+ years",
        "6+ years",
        "minimum 3 years",
        "3-5 years",
        "3 to 5 years",
        "4-6 years",
        "3 years of experience",
        "4 years of experience",
        "5 years of experience",
        "experienced professionals only",
    ]

    if any(term in combined for term in exclusions):
        return False

    # Explicit fresher / entry-level vacancies.
    fresher_terms = [
        "fresher",
        "freshers",
        "entry level",
        "entry-level",
        "graduate trainee",
        "trainee",
        "no experience",
        "0-1 year",
        "0-2 year",
        "0 to 2 year",
        "1-2 year",
        "1 to 2 year",
    ]

    if any(term in combined for term in fresher_terms):
        return True

    # Extract numerical experience ranges.
    patterns = [
        r"(\d+)\s*[-–to]+\s*(\d+)\s*years?",
        r"(\d+)\s*years?",
    ]

    for pattern in patterns:
        matches = re.findall(pattern, experience)

        for match in matches:
            if isinstance(match, tuple):
                minimum, maximum = map(int, match)

                if maximum <= 2:
                    return True

                return False

            years = int(match)

            return years <= 2

    # If experience is missing, only allow an explicit
    # fresher indication elsewhere in the listing.
    return any(term in title + " " + description
               for term in fresher_terms)


# ==================================================
# JOB LINK VALIDATION
# ==================================================

def get_application_link(job):
    fields = (
        "apply_url",
        "application_url",
        "application_link",
        "job_url",
        "url",
        "link",
    )

    for field in fields:
        url = get_job_field(job, field)

        if valid_job_url(url):
            return url

    return ""


# ==================================================
# LOCATION PRIORITY
# ==================================================

def location_score(job):
    location = get_job_field(
        job, "city", "location", "state"
    ).lower()

    if "hyderabad" in location:
        return 0

    if any(term in location for term in (
        "remote", "work from home", "work-from-home"
    )):
        return 1

    if "india" in location:
        return 2

    return 3


# ==================================================
# RESUME SUGGESTIONS
# ==================================================

def make_resume_points(job):
    title = get_job_field(
        job, "title", "job_title"
    ).lower()

    skills = get_job_field(
        job, "skills", "required_skills"
    )

    points = []

    if skills:
        points.append(
            f"Highlight genuine projects and practical "
            f"experience involving: {skills[:180]}."
        )

    if any(word in title for word in (
        "developer", "engineer", "program"
    )):
        points.append(
            "Showcase programming projects, debugging "
            "and problem-solving skills."
        )

    elif any(word in title for word in ("test", "qa")):
        points.append(
            "Highlight testing projects, test cases, "
            "bug reporting and SQL knowledge."
        )

    elif any(word in title for word in ("support", "technical")):
        points.append(
            "Highlight troubleshooting and technical "
            "support skills."
        )

    else:
        points.append(
            "Highlight academic projects and relevant "
            "technical skills."
        )

    return points[:2]


# ==================================================
# SOFTWARE JOB FORMATTING
# ==================================================

def format_software_job(job, number):
    title = get_job_field(
        job, "title", "job_title"
    ) or "Job title not provided"

    company = get_job_field(
        job, "company", "company_name"
    ) or "Not disclosed"

    location = get_job_field(
        job, "city", "location", "state"
    ) or "Not disclosed"

    experience = get_job_field(
        job,
        "experience",
        "experience_required",
        "experience_level"
    ) or "Fresher / 0-2 years indicated"

    salary = get_job_field(
        job, "salary", "salary_range", "ctc"
    ) or "Not disclosed"

    skills = get_job_field(
        job, "skills", "required_skills"
    ) or "Not disclosed"

    description = get_job_field(
        job, "description", "job_description", "details"
    ) or "Full description not supplied."

    posted = get_job_field(
        job, "posted", "posted_date", "created_at"
    ) or "Not disclosed"

    job_type = get_job_field(
        job, "type", "job_type"
    ) or "Not disclosed"

    apply_link = get_application_link(job)

    if not apply_link:
        return ""

    how_to_apply = get_job_field(
        job, "how_to_apply", "application_process"
    )

    resume_points = make_resume_points(job)

    resume_text = "\n".join(
        f"• {point}" for point in resume_points
    )

    return (
        f"{number}. {title}\n"
        f"Company: {company}\n"
        f"Location: {location}\n"
        f"Experience: {experience}\n"
        f"Job type: {job_type}\n"
        f"Salary: {salary}\n"
        f"Posted: {posted}\n\n"
        f"JOB DESCRIPTION\n"
        f"{description[:550]}\n\n"
        f"ELIGIBILITY / REQUIRED SKILLS\n"
        f"{skills[:300]}\n\n"
        f"APPLICATION PROCESS\n"
        f"{how_to_apply[:200] if how_to_apply else 'See the job/application page.'}\n\n"
        f"RESUME POINTS TO HIGHLIGHT\n"
        f"{resume_text}\n\n"
        f"DIRECT JOB / APPLICATION LINK\n"
        f"{apply_link}\n"
        f"Source: Youth4work public job listing\n"
    )


# ==================================================
# COLLECT SOFTWARE JOBS
# ==================================================

def collect_software_jobs():
    results = []
    seen = set()

    for query, job_type in SOFTWARE_SEARCHES:
        try:
            response = youth_api_request(
                "search_jobs",
                {
                    "query": query,
                    "type": job_type
                }
            )

            jobs = find_job_list(response)

            print(
                f"Search '{query}' returned {len(jobs)} jobs."
            )

            for job in jobs:
                title = get_job_field(
                    job, "title", "job_title"
                )

                if not title:
                    continue

                if not is_fresher_job(job):
                    continue

                detailed_job = fetch_job_details(job)

                # Recheck experience after fetching full details.
                if not is_fresher_job(detailed_job):
                    continue

                link = get_application_link(detailed_job)

                if not link:
                    print(f"Skipped job without valid link: {title}")
                    continue

                job_id = get_job_id(detailed_job)

                key = (
                    job_id
                    or link.rstrip("/").lower()
                    or title.lower()
                )

                if key in seen:
                    continue

                seen.add(key)
                results.append(detailed_job)

        except Exception as error:
            print(f"Software search error '{query}': {error}")

    results.sort(key=location_score)

    return results


# ==================================================
# SEND SOFTWARE ALERT
# ==================================================

def send_software_alert():
    today = datetime.now(IST).strftime("%d %b %Y")

    jobs = collect_software_jobs()
    entries = []

    for index, job in enumerate(jobs[:8], 1):
        formatted = format_software_job(job, index)

        if formatted:
            entries.append(formatted)

    if not entries:
        entries.append(
            "No matching 0-2 year software vacancies with "
            "a valid job/application link were returned today.\n\n"
            "This does not mean there are no vacancies. "
            "Check the additional job sources below."
        )

    additional_sources = "\n".join(
        f"• {name}: {url}"
        for name, url in SOFTWARE_SOURCES
    )

    footer = (
        "FILTERS:\n"
        "Experience: 0-2 years.\n"
        "Priority: Hyderabad, then remote and India.\n\n"
        "LINK INFORMATION:\n"
        "Links are taken from the job listing API. "
        "A listing page is not necessarily the employer's "
        "own careers page. Confirm the employer and vacancy "
        "status before applying.\n\n"
        "ADDITIONAL JOB SOURCES\n"
        + additional_sources
    )

    send_message_with_entries(
        "💻 SOFTWARE JOB ALERT - INDIA",
        f"📅 {today}\n"
        "Experience: Freshers / 0-2 years\n"
        "Priority: Hyderabad → Remote → Other Indian cities.",
        entries,
        footer,
    )


# ==================================================
# MAIN WORKFLOW
# ==================================================

def main():
    alert_type = os.environ.get(
        "ALERT_TYPE", "ALL"
    ).upper()

    print(f"Starting job alert: {alert_type}")

    if alert_type in ("ALL", "GOVERNMENT JOBS"):
        send_government_alert()

    if alert_type in ("ALL", "FRESHER SOFTWARE JOBS"):
        send_software_alert()

    print("Job alert workflow completed.")


if __name__ == "__main__":
    main()
