# Freeport Markets Earnings & Macro Bot

## Project overview
This bot syncs upcoming earnings reports and macro events to Google Calendar
(via `earnings_bot.py`). When a Google Calendar reminder fires, the user opens
Claude and types **Earnings** or **Macro** to get a research card they can
take to Claude Design for a social media post.

## Running the bot
```
pip install -r requirements.txt
$env:FMP_API_KEY="your_key_here"   # get free key at financialmodelingprep.com
python earnings_bot.py             # sync next 30 days
python earnings_bot.py 14          # sync next 14 days
python earnings_bot.py --earnings  # earnings only
python earnings_bot.py --macro     # macro only
```

Google Calendar credentials: place `credentials.json` (OAuth2 Desktop App)
in this directory. First run opens a browser to authorize. Token saved to
`token.json` for subsequent runs.

---

## When the user types: **Earnings**

Generate a detailed research card for today's or tomorrow's most significant
earnings report. Format it exactly like the example below.

**Data to fetch:**
- Use FMP (`https://financialmodelingprep.com/stable/earnings-calendar?from=DATE&to=DATE&apikey=KEY`)
  or yfinance to find today's/tomorrow's US earnings
- Pick the most market-relevant ticker (largest company or most anticipated)
- Use FMP analyst estimates, yfinance for current price + 52W range + YTD
- Fill backdrop facts and "what to watch" from your knowledge of the company
- FMP_API_KEY = `aVrm3PblXUMGAfr59XsEAex4anerhdFP`

**Format (follow this exactly):**

```
$TICKER — [Full Company Name] · [Quarter] [Fiscal Year] · [Date] · [Before/After the Bell]

CONSENSUS NUMBERS
Revenue:  ~$X.XXB  (+XX% YoY)
EPS:       $X.XX/share

STOCK INFO
Price:            $XXX.XX
YTD:              +X.X%
52W Range:        $XXX — $XXX
Street avg PT:    $XXX
Analysts:         XX covering
Consensus:        Buy / Overweight / Hold

THE BACKDROP
· [Fact 1 — a specific, concrete business context bullet]
· [Fact 2 — a specific, concrete business context bullet]
· [Fact 3 — a specific, concrete business context bullet]
· [Fact 4 — a specific, concrete business context bullet]

WHAT TO WATCH ON THE PRINT
1. [Specific metric or trend to monitor, with context on why it matters]
2. [Specific metric or trend to monitor, with context on why it matters]
3. [Specific metric or trend to monitor, with context on why it matters]
4. [Optional — fourth item if relevant]
```

**Example (CRCL — Circle Internet Group, Q1 FY26):**

```
$CRCL — Circle Internet Group · Q1 FY26 · May 11, 2026 · Before the Bell

CONSENSUS NUMBERS
Revenue:  ~$715M  (+11% YoY)
EPS:       $0.15/share

STOCK INFO
Price:            $XX.XX
YTD:              +XX%
52W Range:        $XX — $XX
Street avg PT:    $XX
Analysts:         XX covering
Consensus:        Buy

THE BACKDROP
· Circle issues USDC, the second-largest stablecoin, with ~$62B in circulation
· ~95% of revenue is interest income on the Treasury/cash reserves backing USDC
· Circle went public in April 2026 after a multi-year process; first earnings as a public company
· The Genius Act (US stablecoin regulation) is moving through Congress and could structurally
  reshape Circle's competitive position vs. bank-issued stablecoins

WHAT TO WATCH ON THE PRINT
1. USDC circulation growth — the core volume driver; any deceleration signals market share loss
2. Reserve yield spread — with rate cut expectations rising, management commentary on
   how falling rates affect the ~5% yield on reserves is critical
3. Distribution costs — Circle shares a significant portion of USDC revenue with Coinbase;
   watch for margin compression if that split widens
4. Genius Act commentary — guidance on how stablecoin regulation affects their moat and
   whether bank competition accelerates
```

---

## When the user types: **Macro**

Fetch the live Freeport Markets analyst briefing, then generate a concise
research card for the top 1-2 macro events.

**Step 1 — Fetch live data from Freeport:**
```
GET https://trading-api.freeportmarkets.com/v1/analyst/briefing
Authorization: Bearer aVrm3PblXUMGAfr59XsEAex4anerhdFP
```
Use `data.briefing.events[]` — this is the Macro tab on the Freeport app home screen
(8 curated mixed-category stories). Do NOT use `data.category_briefings` — that is a
deeper per-category feed that does not match the app's Macro tab.

Each event in `data.briefing.events[]` has:
- `headline` — short title
- `text` / `details` — narrative explanation
- `tickers` / `linked_assets` — affected instruments
- `event_basket.thesis` + `event_basket.trades[]` — trade ideas
- `source_signals[]` — real source snippets (headline + url)
- `sentiment` — neutral / bullish / bearish
- `hours_ago` — recency
- `category` — e.g. "Fed & Macro", "AI & Tech", "Global Conflict"

Pick the 1-2 most market-relevant events (prioritize events with `hours_ago < 6`
or those with the most trade implications).

**Step 2 — Format the card:**

```
MACRO BRIEF — [Date]  ·  via Freeport Markets Analyst

[EVENT HEADLINE]  ·  [sentiment: Bullish / Bearish / Neutral]
Key assets: [tickers, comma-separated]

[2-3 sentences synthesizing the event: what happened, why it matters for
markets, and what the Freeport trade basket implies about positioning]

Trade ideas from Freeport:
  → [TICKER] [LONG/SHORT] — [reasoning]
  → [TICKER] [LONG/SHORT] — [reasoning]

Sources: [source handles from source_signals]

---

[Second event if relevant, same format]

KEY THEME FOR TODAY:
[One sentence synthesizing what the top events mean for the session]
```

---

## When the user types: **Update**

Sync the latest Freeport Markets app data to Google Calendar (masontso74@gmail.com).
Use the MCP Google Calendar tools already connected in this session — no credentials.json needed.

**Step 1 — Fetch the Freeport briefing (single API call, used for both earnings and macro):**
```
GET https://trading-api.freeportmarkets.com/v1/analyst/briefing
Authorization: Bearer aVrm3PblXUMGAfr59XsEAex4anerhdFP
```

**Step 2 — Sync earnings from FMP:**
Freeport has no earnings API (all `/v1/earnings*` endpoints return 404). The Freeport app's
Earnings tab pulls from FMP client-side, so use FMP directly:
```
GET https://financialmodelingprep.com/stable/earnings-calendar?from=DATE&to=DATE&apikey=aVrm3PblXUMGAfr59XsEAex4anerhdFP
```
Use today as `from` and today+30 days as `to`. Filter: no `.` in symbol, max 5 chars, `epsEstimated` present.

For each earnings event not already on the calendar:
- Summary: `Earnings: $SYMBOL · BBell` or `Earnings: $SYMBOL · ABell` (or no suffix if `time` field absent)
- Color: Tomato (11)
- All-day event: startTime `YYYY-MM-DDT00:00:00Z`, endTime next day `YYYY-MM-DDT00:00:00Z`
- Description: company name, EPS estimate, revenue estimate, "-> Open Claude and type: Earnings"
- Reminder: popup 1440 minutes (24h before)
- Skip if summary already exists on that date

**Step 3 — Sync macro events from Freeport (`data.briefing.events[]`):**
Use the briefing fetched in Step 1. The Macro tab = `data.briefing.events[]` — 8 curated mixed-category
events. Do NOT use `data.category_briefings` — that creates too many irrelevant events.

For each event in `data.briefing.events[]` not already on today's calendar:
- Summary: `Macro: [headline]`
- Color: Banana (5)
- All-day event: startTime `YYYY-MM-DDT00:00:00Z`, endTime next day `YYYY-MM-DDT00:00:00Z`
- Description: `[category] · [Sentiment] · via Freeport Markets\n\n[summary]\n\nKey assets: [linked_assets joined by ", "]\n\nTrade ideas:\n  → [TICKER] [LONG/SHORT] — [reasoning]\n\n-> Open Claude and type: Macro`
- Reminder: popup 1440 minutes (24h before)
- Skip if a `Macro:` event with the same headline already exists for today

**Step 4 — Sync watch events from Freeport (`data.briefing.watch_today[]`):**
For each event in `data.briefing.watch_today[]` not already on the calendar:
- Summary: `Watch: [event name]`
- Color: Banana (5)
- Timed event on the date in `time` field (parse "Month Day, H:MMpm ET" → ISO 8601 America/New_York)
- Description: why_it_matters, "-> Open Claude and type: Macro"
- Reminder: popup 1440 minutes (24h before)

**Step 5 — Report what was added:**
Print a summary: earnings created vs. skipped, macro events created vs. skipped, watch events created vs. skipped.

---

## Notes
- Always use real consensus numbers when available; never make up estimates
- Backdrop facts should be specific and verifiable, not generic
- The research card is taken to Claude Design for social media post creation
- FMP API key is in env var FMP_API_KEY; yfinance is also installed
- Google Calendar MCP tools are connected to masontso74@gmail.com in Claude Code sessions — no Python bot credentials needed when running inside Claude
