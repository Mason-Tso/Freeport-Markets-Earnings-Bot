"""
Freeport Markets Earnings & Macro Calendar Bot

Fetches upcoming earnings and macro events from Financial Modeling Prep (FMP)
and syncs them to Google Calendar with day-before reminders.

SETUP (one-time):
1. FMP API key (free tier works):
   -> https://financialmodelingprep.com/developer/docs/
   -> Set env var:  $env:FMP_API_KEY="your_key"   (PowerShell)

2. Google Calendar credentials:
   -> https://console.cloud.google.com/
   -> Create project -> Enable "Google Calendar API"
   -> Credentials -> OAuth 2.0 Client ID -> Desktop app -> Download JSON
   -> Save as credentials.json in this directory

USAGE:
   python earnings_bot.py              # sync next 30 days
   python earnings_bot.py 14           # sync next 14 days
   python earnings_bot.py --earnings   # earnings only
   python earnings_bot.py --macro      # macro only
"""

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import requests

# Load .env if present
_env = Path(__file__).parent / ".env"
if _env.exists():
    for line in _env.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


FMP_BASE = "https://financialmodelingprep.com/stable"
FMP_API_KEY = os.environ.get("FMP_API_KEY", "")
FREEPORT_BASE = "https://trading-api.freeportmarkets.com"
SCOPES = ["https://www.googleapis.com/auth/calendar"]
CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"


def require_fmp_key():
    if not FMP_API_KEY:
        print("ERROR: FMP_API_KEY environment variable not set.")
        print("  Get a free key -> https://financialmodelingprep.com/developer/docs/")
        print("  Then run:  $env:FMP_API_KEY='your_key'")
        sys.exit(1)


def get_google_calendar_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                print(f"ERROR: {CREDENTIALS_FILE} not found.")
                print("  Download from Google Cloud Console:")
                print("  APIs & Services -> Credentials -> OAuth 2.0 -> Download JSON")
                print("  Save it as credentials.json in this directory.")
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
    return build("calendar", "v3", credentials=creds)


def fmp_get(endpoint, params=None):
    p = dict(params or {})
    p["apikey"] = FMP_API_KEY
    resp = requests.get(f"{FMP_BASE}/{endpoint}", params=p, timeout=30)
    resp.raise_for_status()
    return resp.json()


def get_earnings_calendar(from_dt, to_dt):
    # FMP moved to /stable/ endpoints in late 2025
    data = fmp_get("earnings-calendar", {
        "from": from_dt.strftime("%Y-%m-%d"),
        "to": to_dt.strftime("%Y-%m-%d"),
    })
    if not isinstance(data, list):
        return []
    # US stocks only: no dot, max 5 chars, must have an estimate
    return [
        e for e in data
        if e.get("symbol") and "." not in e["symbol"]
        and len(e["symbol"]) <= 5
        and e.get("epsEstimated") is not None
    ]


def get_macro_calendar(from_dt, to_dt):
    # Economic calendar requires FMP paid plan; returns [] on free tier
    try:
        data = fmp_get("economic-calendar", {
            "from": from_dt.strftime("%Y-%m-%d"),
            "to": to_dt.strftime("%Y-%m-%d"),
            "country": "US",
        })
        if not isinstance(data, list):
            return []
        return [e for e in data if e.get("impact") in ("High", "Medium")]
    except Exception:
        return []


def get_freeport_macro_briefing():
    """Fetch the latest Fed & Macro briefing from Freeport's analyst endpoint."""
    try:
        resp = requests.get(
            f"{FREEPORT_BASE}/v1/analyst/briefing",
            headers={"Authorization": f"Bearer {FMP_API_KEY}"},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json().get("data", {})
        briefing = data.get("category_briefings", {}).get("Fed & Macro", {})
        return briefing
    except Exception:
        return {}


def fmt_rev(val):
    if val is None:
        return None
    if val >= 1e9:
        return f"${val/1e9:.2f}B"
    return f"${val/1e6:.0f}M"


def format_earnings_description(e):
    timing_map = {"bmo": "Before the Bell", "amc": "After the Bell"}
    timing = timing_map.get(e.get("time", ""), e.get("time") or "TBD")
    lines = [f"${e['symbol']} · {timing}"]

    eps_est = e.get("epsEstimated")
    eps_act = e.get("eps")
    if eps_est is not None:
        lines.append(f"EPS Estimate: ${eps_est:.2f}")
    if eps_act is not None:
        lines.append(f"EPS Actual:   ${eps_act:.2f}")

    rev_est = fmt_rev(e.get("revenueEstimated"))
    rev_act = fmt_rev(e.get("revenue"))
    if rev_est:
        lines.append(f"Revenue Est:  {rev_est}")
    if rev_act:
        lines.append(f"Revenue Act:  {rev_act}")

    lines += ["", "-> Open Claude and type: Earnings"]
    return "\n".join(lines)


def format_macro_description(e):
    unit = e.get("unit", "")
    lines = [
        f"Event:    {e.get('event', '?')}",
        f"Impact:   {e.get('impact', '?')}",
    ]
    if e.get("estimate") is not None:
        lines.append(f"Estimate: {e['estimate']}{unit}")
    if e.get("previous") is not None:
        lines.append(f"Previous: {e['previous']}{unit}")
    if e.get("actual") is not None:
        lines.append(f"Actual:   {e['actual']}{unit}")
    lines += ["", "-> Open Claude and type: Macro"]
    return "\n".join(lines)


def event_exists(service, summary, date_str):
    try:
        result = service.events().list(
            calendarId="primary",
            timeMin=f"{date_str}T00:00:00Z",
            timeMax=f"{date_str}T23:59:59Z",
            singleEvents=True,
            maxResults=50,
        ).execute()
        return any(item.get("summary") == summary for item in result.get("items", []))
    except HttpError:
        return False


def create_event(service, summary, date_str, description, color_id=None):
    body = {
        "summary": summary,
        "description": description,
        "start": {"date": date_str},
        "end": {"date": date_str},
        "reminders": {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": 1440}],  # 24h before
        },
    }
    if color_id:
        body["colorId"] = color_id
    return service.events().insert(calendarId="primary", body=body).execute()


def sync_earnings(service, events):
    created = skipped = errors = 0
    for e in events:
        if not e.get("symbol") or not e.get("date"):
            continue
        date_str = e["date"][:10]
        short_timing = {"bmo": " · BBell", "amc": " · ABell"}.get(e.get("time", ""), "")
        summary = f"Earnings: ${e['symbol']}{short_timing}"
        if event_exists(service, summary, date_str):
            skipped += 1
            continue
        try:
            create_event(service, summary, date_str, format_earnings_description(e), color_id="11")
            created += 1
        except HttpError as ex:
            print(f"    Error ({e['symbol']}): {ex}")
            errors += 1
    return created, skipped, errors


def sync_macro(service, events):
    created = skipped = errors = 0
    for e in events:
        if not e.get("event") or not e.get("date"):
            continue
        date_str = e["date"][:10]
        summary = f"Macro: {e['event']}"
        if event_exists(service, summary, date_str):
            skipped += 1
            continue
        try:
            create_event(service, summary, date_str, format_macro_description(e), color_id="5")
            created += 1
        except HttpError as ex:
            print(f"    Error ({e['event']}): {ex}")
            errors += 1
    return created, skipped, errors


def main():
    args = sys.argv[1:]
    only_earnings = "--earnings" in args
    only_macro = "--macro" in args
    days_args = [a for a in args if a.isdigit()]
    days_ahead = int(days_args[0]) if days_args else 30

    require_fmp_key()

    today = datetime.now().date()
    end = today + timedelta(days=days_ahead)

    print(f"Freeport Markets Calendar Bot")
    print(f"Range: {today} to {end}  ({days_ahead} days)\n")

    print("Connecting to Google Calendar...")
    service = get_google_calendar_service()
    print("  Connected\n")

    if not only_macro:
        print("Fetching earnings calendar from FMP...")
        earnings = get_earnings_calendar(today, end)
        print(f"  {len(earnings)} US earnings found")
        c, s, err = sync_earnings(service, earnings)
        print(f"  Created: {c}  |  Already exists: {s}  |  Errors: {err}\n")

    if not only_earnings:
        print("Fetching macro calendar from FMP...")
        macro = get_macro_calendar(today, end)
        print(f"  {len(macro)} high/medium-impact US events found")
        c, s, err = sync_macro(service, macro)
        print(f"  Created: {c}  |  Already exists: {s}  |  Errors: {err}\n")

        print("Fetching Freeport macro briefing...")
        briefing = get_freeport_macro_briefing()
        if briefing:
            headline = briefing.get("headline", "")
            events = briefing.get("events", [])
            print(f"  Headline: {headline}")
            print(f"  {len(events)} Fed & Macro event(s) in current briefing")
            for ev in events[:3]:
                print(f"    · {ev.get('headline', '')}")
        else:
            print("  Freeport briefing unavailable")
        print()

    print("Done. Check Google Calendar for new events.")
    print("Each event has a 24h-before reminder to prompt content creation.")
    print("\nWhen the reminder fires:")
    print("  Type 'Earnings' in Claude -> full research card")
    print("  Type 'Macro' in Claude    -> macro event analysis")


if __name__ == "__main__":
    main()
