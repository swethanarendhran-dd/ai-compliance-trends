import feedparser
import requests
import os
from datetime import datetime, timedelta, timezone

AI_FEEDS = [
    "https://venturebeat.com/category/ai/feed/",
    "https://www.technologyreview.com/feed/",
    "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "https://openai.com/blog/rss.xml",
    "https://blogs.microsoft.com/ai/feed/",
]

COMPLIANCE_FEEDS = [
    "https://iapp.org/feed/",
    "https://www.jdsupra.com/topics/artificial-intelligence/rss/",
    "https://www.nist.gov/blogs/cybersecurity-insights/rss.xml",
    "https://www.complianceweek.com/rss/news",
]


def fetch_recent_articles(feed_url, days=1, max_per_feed=3):
    try:
        feed = feedparser.parse(feed_url, agent="Mozilla/5.0")
    except Exception as e:
        print(f"  Parse error for {feed_url}: {e}")
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    articles = []

    for entry in feed.entries[:15]:
        published = None
        for attr in ("published_parsed", "updated_parsed"):
            raw = getattr(entry, attr, None)
            if raw:
                try:
                    published = datetime(*raw[:6], tzinfo=timezone.utc)
                    break
                except Exception:
                    pass

        # Include if date unknown (can't filter) or within cutoff
        if published and published < cutoff:
            continue

        summary = getattr(entry, "summary", "") or ""
        # Strip HTML tags simply
        import re
        summary = re.sub(r"<[^>]+>", "", summary).strip()
        summary = summary[:220] + "…" if len(summary) > 220 else summary

        articles.append({
            "title": entry.get("title", "No title").strip(),
            "link": entry.get("link", ""),
            "summary": summary,
            "date": published.strftime("%b %d") if published else "Recent",
        })

        if len(articles) >= max_per_feed:
            break

    return articles


def collect_articles(feeds, label, max_total=6):
    seen_titles = set()
    results = []
    for url in feeds:
        print(f"  Fetching: {url}")
        for art in fetch_recent_articles(url):
            key = art["title"].lower()[:60]
            if key not in seen_titles:
                seen_titles.add(key)
                results.append(art)
            if len(results) >= max_total:
                break
        if len(results) >= max_total:
            break
    print(f"  {label}: {len(results)} articles found")
    return results


def build_blocks(ai_articles, compliance_articles):
    today = datetime.now().strftime("%B %d, %Y")
    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"Daily AI & Compliance Trends — {today}", "emoji": True},
        },
        {"type": "divider"},
        {"type": "section", "text": {"type": "mrkdwn", "text": ":robot_face: *AI Trends*"}},
    ]

    if ai_articles:
        for a in ai_articles:
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"• *<{a['link']}|{a['title']}>* _{a['date']}_\n{a['summary']}",
                },
            })
    else:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "_No recent AI articles this week._"}})

    blocks.append({"type": "divider"})
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": ":shield: *Compliance Trends*"}})

    if compliance_articles:
        for a in compliance_articles:
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"• *<{a['link']}|{a['title']}>* _{a['date']}_\n{a['summary']}",
                },
            })
    else:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "_No recent compliance articles this week._"}})

    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": "_Automated weekly digest via GitHub Actions_"}],
    })
    return blocks


def send_slack_dm(token, user_id, blocks):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # Open DM channel with the user
    resp = requests.post(
        "https://slack.com/api/conversations.open",
        headers=headers,
        json={"users": user_id},
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"conversations.open failed: {data.get('error')}")

    channel_id = data["channel"]["id"]

    # Post message
    resp = requests.post(
        "https://slack.com/api/chat.postMessage",
        headers=headers,
        json={
            "channel": channel_id,
            "text": "Daily AI & Compliance Trends",
            "blocks": blocks,
        },
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"chat.postMessage failed: {data.get('error')}")

    print(f"Message sent to DM channel {channel_id}")


def main():
    token = os.environ["SLACK_BOT_TOKEN"]
    user_id = os.environ["SLACK_USER_ID"]

    print("Fetching AI trends...")
    ai_articles = collect_articles(AI_FEEDS, "AI")

    print("Fetching compliance trends...")
    compliance_articles = collect_articles(COMPLIANCE_FEEDS, "Compliance")

    blocks = build_blocks(ai_articles, compliance_articles)

    print("Sending Slack DM...")
    send_slack_dm(token, user_id, blocks)
    print("Done.")


if __name__ == "__main__":
    main()
