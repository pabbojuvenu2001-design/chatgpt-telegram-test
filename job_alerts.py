
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

IST = timezone(timedelta(hours=5, minutes=30))

SEARCHES = {
    "GOVERNMENT JOBS": [
        "site:upsc.gov.in recruitment vacancy India",
        "site:ssc.gov.in recruitment notification",
        "site:ibps.in recruitment notification",
        "site:rrbcdg.gov.in recruitment notification",
        "Telangana government recruitment TGPSC notification",
    ],
    "FRESHER SOFTWARE JOBS": [
        "software developer fresher jobs India hiring",
        "off campus hiring 2026 software engineer India",
        "IT support testing QA fresher jobs India",
        "graduate engineer trainee software India hiring",
        "0 to 1 years software jobs Hyderabad India",
    ],
}

def get_feed(query):
    params = urllib.parse.urlencode({
        "q": query,
        "hl": "en-IN",
        "gl": "IN",
        "ceid": "IN:en",
    })
    url = "https://news.google.com/rss/search?" + params
    request = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return ET.fromstring(response.read())

def collect_jobs():
    results = {category: [] for category in SEARCHES}
    seen = set()
    cutoff = datetime.now(timezone.utc) - timedelta(days=3)

    for category, queries in SEARCHES.items():
        for query in queries:
            try:
                root = get_feed(query)
                for item in root.findall(".//item"):
                    title = unescape(item.findtext("title", ""))
                    link = item.findtext("link", "")
                    source = item.findtext("source", "Google News")
                    pub_date = item.findtext("pubDate", "")

                    if not title or not link:
                        continue

                    key = title.strip().lower()
                    if key in seen:
                        continue

                    try:
                        published = parsedate_to_datetime(pub_date)
                        if published < cutoff:
                            continue
                    except (TypeError, ValueError):
                        published = None

                    seen.add(key)
                    results[category].append({
                        "title": title,
                        "link": link,
                        "source": source,
                        "date": published,
                    })
            except Exception as error:
                print(f"Feed error for {query}: {error}")

    return results

def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message,
        "disable_web_page_preview": "true",
    }).encode()

    request = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(request, timeout=30) as response:
        print(response.read().decode())

def main():
    jobs = collect_jobs()
    today = datetime.now(IST).strftime("%d %b %Y")

    for category, listings in jobs.items():
        message = f"📢 {category}\n📅 {today}\n\n"

        if not listings:
            message += "No recent listings found in today's feed check."
        else:
            for index, job in enumerate(listings[:10], 1):
                message += (
                    f"{index}. {job['title']}\n"
                    f"Source: {job['source']}\n"
                    f"Feed link: {job['link']}\n\n"
                )

        message += (
            "\nNote: These are feed results, not individually "
            "verified vacancies. Check the employer's official "
            "website for eligibility, deadline and application status."
        )

        send_telegram(message)

if __name__ == "__main__":
    main()
