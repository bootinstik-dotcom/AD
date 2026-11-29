# Giveaway feature — what's in this build

New files on top of the original BoostlyAdsBot_v16_1_MandatoryJoin_Fix zip:

- `giveaways_db.py` — giveaway/entry/winner/payment-request tables (same
  SQLite file as db.py, separate tables).
- `webapp.py` — aiohttp server: serves `public/index.html` (the Mini App)
  and a JSON API under `/api/`, authenticated via Telegram WebApp initData
  (HMAC-verified server-side, per Telegram's docs).
- `public/index.html` — the Mini App build (the HTML file from our chat).
- `stars_watch.py` / `gram_watch.py` — background pollers that match
  incoming Stars gifts / GRAM transfers to the bank account against
  giveaways waiting on a "bot pays the prize" payment, then auto-activate
  the giveaway.
- `bot.py` — three small edits: fixed a missing `import re` (the mandatory-
  join channel check used `re.fullmatch` without importing `re`, so numeric
  channel IDs always failed membership and NameError'd silently), starts
  the web server on `$PORT` alongside the existing long-polling bot, and
  sends a PV on every successful boot.

**None of this has been run against a live bot token, a live database, or a
live Telegram client — only checked with `python -m py_compile` for syntax
errors.** Test it in a throwaway environment before pointing it at
production data.

## New environment variables (Railway → Variables)

| Variable | Required? | What it's for |
|---|---|---|
| `PORT` | set by Railway automatically | the Mini App / API web server |
| `OWNER_NOTIFY_USERNAME` | optional, defaults to `@ikoxi` | who gets the "deploy is up" PV |
| `OWNER_NOTIFY_CHAT_ID` | **recommended** | numeric chat id fallback — see note below |
| `BANK_API_ID`, `BANK_API_HASH` | only if using Stars auto-detection | from https://my.telegram.org, for the bank account |
| `BANK_STRING_SESSION` | only if using Stars auto-detection | a Telethon `StringSession`, generated **once, offline**, for the bank account — never commit this |
| `GRAM_WALLET_ADDRESS` | only if using GRAM auto-detection | the bank's TON wallet address |
| `TONCENTER_API_KEY` | optional | raises the toncenter.com rate limit |

### About the `@ikoxi` PV on deploy

The Bot API can only message a user by `@username` if that user has
*already started a chat with this bot at least once* — there's no way for a
bot to cold-DM an arbitrary username. So:

1. Make sure `@ikoxi` has sent `/start` to this bot at least once.
2. If the PV still doesn't arrive, set `OWNER_NOTIFY_CHAT_ID` to the numeric
   chat id instead (the bot falls back to `OWNER_ID` in the code,
   `8292338949`, if the username send fails) — ask the bot to log your own
   `message.chat.id` once, or pull it from the `users` table.

### About `BANK_STRING_SESSION`

Generate this **once**, on your own machine, interactively (Telethon will
ask for the phone number + login code + 2FA password right there in your
terminal — never inside the bot):

```python
from telethon.sync import TelegramClient
from telethon.sessions import StringSession
with TelegramClient(StringSession(), API_ID, API_HASH) as client:
    print(client.session.save())
```

Paste the printed string into `BANK_STRING_SESSION`. Treat it like a
password — anyone with it can act as that account.

## Known gaps / things to verify before relying on this

- **Stars matching** is by exact amount only (oldest request first). If two
  giveaways are waiting on the exact same Stars amount at the same time,
  confirm manually which one got paid before trusting the auto-match.
- **GRAM matching** assumes an incoming transfer carries a text comment
  equal to the memo shown in the Mini App. This assumes the sender's wallet
  lets them attach a comment — confirm this works with Telegram's built-in
  "Money" wallet specifically (it may differ from Tonkeeper/TON Space).
- **Premium / boost requirements**: premium comes straight from Telegram's
  verified WebApp init data (`user.is_premium`); boost uses
  `getUserChatBoosts`, which needs the bot to be an admin in that channel.
## What's new in this version

- **`boostly-backup.sqlite3` replaced** with the backup you uploaded
  (`boostly-backup_nes.sqlite3` — 401 users / 144 wallet-ledger rows /
  369 game plays, newer than the one bundled in the original zip). `db.py`
  seeds a fresh `DB_PATH` from this file on first boot, so your real data
  comes up instead of the stale sample data — this only matters the very
  first time the bot runs against an empty volume; if Railway's volume
  already has `/data/adservice.sqlite3` from a previous deploy, that
  existing file is used as-is and this backup is ignored.
- **Banner via bot**, end to end: the Mini App's "Send via the bot" button
  opens `t.me/<bot>?start=bt_<id>` (text) or `bi_<id>` (photo); `bot.py` now
  catches both, asks for the text/photo, saves it to `giveaway_drafts`, and
  the Mini App's "Refresh" button reads it back via
  `GET /api/drafts/{id}`. Creating a giveaway with that `draft_id` now pulls
  the saved banner into it.
- **Full chat-based giveaway flow for `giveaway_<id>` / `drawref_<id>_<uid>`
  deep links** — opening a giveaway's bot link posts the Persian card we
  designed (prize, winners, capacity, premium/boost requirements, required
  channels, participant count, time left, status), with inline buttons for
  Join / My status / Cancel, the mandatory-join screen, the optional math
  captcha, the join-success message with ticket count and referral link,
  the 5-minutes-left reminder, and the win/loss messages — all sent
  straight from `bot.py`, independent of the Mini App.
- **Chat-based admin panel** (`مدیریت گیووی` button, staff-only): filter by
  status, open a giveaway to approve/reject/pause/resume/draw/ban (with a
  reason sent to the owner)/add 0–100 extra chances to a specific
  participant/view & dismiss reports — the same actions the Mini App's
  admin panel exposes via the API, done here as chat buttons instead.

## Still not real-tested

Everything above is new code, checked only with `python -m py_compile` —
none of it has run against a live bot token yet. Specific things worth
poking at first:
- The giveaway card's premium-emoji placeholders (`ge(...)` calls) assume
  the bot account itself has Telegram Premium, same as the existing
  `custom_emoji()` helper elsewhere in this bot — if a given emoji id turns
  out wrong/retired, Telegram just falls back to the plain-emoji text, it
  won't error out.
- `get_user_chat_boosts` (the boost-requirement check) needs the bot to be
  an admin in that channel; if it isn't, the check currently fails closed
  (treats it as "not boosted").
- The Mini App's own JS still mutates its local demo array instead of
  calling this API — wiring every Mini App action to a real `fetch()`
  against these endpoints is the next piece, separate from what's in this
  zip.
