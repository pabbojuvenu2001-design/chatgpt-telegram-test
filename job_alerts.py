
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
        "Telangana government jobs BTech ECE recruitment",
    ],
    "FRESHER SOFTWARE JOBS": [
        "software developer fresher jobs India hiring",
        "off campus hiring 2026 software engineer India",
        "IT support testing QA fresher jobs India",
        "graduate engineer trainee software India hiring",
        "0 to 1 years software jobs Hyderabad India",
        "fresher software jobs remote India",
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
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        return ET.fromstring(response.read())


def collect_jobs(category):
    results = []
    seen = set()

    cutoff = datetime.now(timezone.utc) - timedelta(days=3)

    for query in SEARCHES[category]:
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
                    continue

                seen.add(key)

                results.append({
                    "title": title,
                    "link": link,
                    "source": source,
                    "date": published,
                })

        except Exception as error:
            print(f"Feed error for {query}: {error}")

    results.sort(
        key=lambda job: job["date"],
        reverse=True
    )

    return results


def send_telegram(message):
    url = (
        f"https://api.telegram.org/bot"
        f"{BOT_TOKEN}/sendMessage"
    )

    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message,
        "disable_web_page_preview": "true",
    }).encode()

    request = urllib.request.Request(url, data=data)

    with urllib.request.urlopen(request, timeout=30) as response:
        print(response.read().decode())


def send_category_alert(category):
    listings = collect_jobs(category)

    today = datetime.now(IST).strftime("%d %b %Y")

    message = (
        f"📢 {category}\n"
        f"📅 {today}\n\n"
    )

    if not listings:
        message += (
            "No recent listings found in today's feed check."
        )
    else:
        for index, job in enumerate(listings[:10], 1):
            message += (
                f"{index}. {job['title']}\n"
                f"Source: {job['source']}\n"
                f"Published: {job['date'].strftime('%d %b %Y')}\n"
                f"Feed link: {job['link']}\n\n"
            )

    message += (
        "\n⚠️ Important:\n"
        "These are recent Google News RSS results, "
        "not individually verified vacancies.\n"
        "Check the official employer website for "
        "eligibility, application deadline and vacancy status."
    )

    send_telegram(message)


def main():
    alert_type = os.environ.get(
        "ALERT_TYPE", "ALL"
    ).upper()

    if alert_type == "ALL":
        categories = list(SEARCHES.keys())

    elif alert_type in SEARCHES:
        categories = [alert_type]

    else:
        raise ValueError(
            f"Unknown alert type: {alert_type}"
        )

    for category in categories:
        send_category_alert(category)


if __name__ == "__main__":
    main()
