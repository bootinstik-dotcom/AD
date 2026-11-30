"""Automatic prize delivery from the bank account, for winners who pick
"deliver to my account" instead of asking for a manual payout.

IMPORTANT — this is the least-tested file in the whole project. The
congratulations message (plain send_message) is solid. The actual gift/
Stars/Premium-sending calls below use raw MTProto constructors
(InputInvoiceStarGift / InputInvoicePremiumGiftStars) that I could not run
against a live account from here — only checked for Python syntax. Test
delivering the *cheapest* gift to a throwaway account before trusting this
with real prizes; on any failure this intentionally leaves the claim as
"requested" (not "paid") and pings the management group so a human finishes
the delivery instead of silently failing.
"""
import logging
import os

import giveaways_db as gdb

log = logging.getLogger("boostly.delivery")


async def _bank_client():
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    import stars_watch
    api_id = int(os.getenv("BANK_API_ID", stars_watch.DEFAULT_BANK_API_ID))
    api_hash = os.getenv("BANK_API_HASH", stars_watch.DEFAULT_BANK_API_HASH)
    session = os.getenv("BANK_STRING_SESSION")
    if not session:
        return None
    client = TelegramClient(StringSession(session), api_id, api_hash)
    await client.connect()
    if not await client.is_user_authorized():
        log.warning("BANK_STRING_SESSION not authorized; can't deliver automatically")
        await client.disconnect()
        return None
    return client


async def _send_star_gift(client, dest, gift_cfg):
    """dest: a resolvable peer (username/id/phone). gift_cfg: the 'config'
    string set per-gift in the admin rates editor (meant to be the gift's
    internal id/slug). UNVERIFIED — see module docstring."""
    from telethon.tl import functions, types
    peer = await client.get_input_entity(dest)
    invoice = types.InputInvoiceStarGift(user_id=peer, gift_id=int(gift_cfg))
    form = await client(functions.payments.GetPaymentFormRequest(invoice=invoice))
    await client(functions.payments.SendStarsFormRequest(
        form_id=form.form_id, invoice=invoice))


async def _send_premium(client, dest, months):
    """UNVERIFIED — see module docstring."""
    from telethon.tl import functions, types
    peer = await client.get_input_entity(dest)
    invoice = types.InputInvoicePremiumGiftStars(user_id=peer, months=int(months))
    form = await client(functions.payments.GetPaymentFormRequest(invoice=invoice))
    await client(functions.payments.SendStarsFormRequest(
        form_id=form.form_id, invoice=invoice))


async def deliver_and_congratulate(bot, winner_row, giveaway, dest):
    """winner_row: a row from gdb.winners_of()/gdb.my_wins(); giveaway: from
    gdb.get_giveaway(); dest: the Telegram username/id the winner gave in
    the claim form (resolved against the bank account, not the bot).
    Returns (delivered: bool, note: str)."""
    client = await _bank_client()
    if client is None:
        return False, "BANK_STRING_SESSION not configured"
    try:
        try:
            if giveaway["category"] == gdb.CAT_GIFTS:
                gifts = __import__("json").loads(gdb.rate("gifts_json"))
                # winner_row["prize_text"] looks like "2× Teddy, 1× Rose" (see
                # rankGiftText in the Mini App) -- re-parse it against the
                # configured gift list to get each gift's id/config and send
                # them one at a time.
                parts = [p.strip() for p in (winner_row["prize_text"] or "").split(",") if p.strip()]
                for part in parts:
                    qty_str, _, name = part.partition("×")
                    name = name.strip()
                    qty = int(qty_str.strip() or 1)
                    gift = next((g for g in gifts if g["n"] == name), None)
                    if not gift or not gift.get("cfg"):
                        raise RuntimeError(f"no config set for gift '{name}'")
                    for _ in range(qty):
                        await _send_star_gift(client, dest, gift["cfg"])
            elif giveaway["category"] == gdb.CAT_PREM:
                months = {"12": 12, "6": 6, "3": 3}.get(
                    "".join(ch for ch in (winner_row["prize_text"] or "") if ch.isdigit()) or "3", 3)
                await _send_premium(client, dest, months)
            else:
                return False, f"category '{giveaway['category']}' isn't auto-deliverable yet (Stars itself, NFTs, TON and manual items still need a human)"
        except Exception as e:
            log.exception("automatic delivery failed")
            return False, f"delivery failed: {e}"

        # Congrats message FROM the bank account itself, then a short promo FROM the bot.
        channel_or_title = (giveaway["channels"][0] if giveaway["channels"] else giveaway["title"])
        congrats = (f"🎉 تبریک {winner_row.get('first_name') or ''} عزیز، "
                    f"شما در قرعه‌کشی {channel_or_title} برنده شدید!").replace("  ", " ")
        try:
            await client.send_message(dest, congrats)
        except Exception:
            log.exception("bank account couldn't message the winner directly")
        try:
            await bot.send_message(
                winner_row["user_id"],
                "🎁 جایزه‌ات تحویل داده شد! برای شرکت در گیووی‌های بعدی، بخش «گیووی‌ها» رو داخل ربات چک کن.")
        except Exception:
            pass
        return True, "delivered"
    finally:
        await client.disconnect()
