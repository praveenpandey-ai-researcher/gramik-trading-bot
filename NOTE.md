# Gramik trading bot: design note

## 1. From a vendor's message to a confirmed deal
```
Vendor "DAP 1350 me 200 bag hai" → clean text → rules parser → (unsure? Gemini, ~25% of msgs) → validate
  → read-back "DAP 50kg, ₹1350, 200 bag, Barabanki. Sahi hai? Haan / Nahi" (+ area rate, or a warning
    if >10% off the cluster median) → "Haan" → rate board (one listing per vendor per product, 72 h expiry)
Buyer "250 bag DAP chahiye" → rank by landed price (price + ~₹0.15/bag/km), full quantity first
  → top 3 | split (fewest vendors, then cheapest) | "none here, nearest cluster is X"
  → buyer picks → stock reduced in one transaction (no overselling) → confirmation to buyer + each vendor
```
In production I'd add a **vendor accept step** (Accept / Decline, 2-hour timeout) before the deal is
final. Board stock can be stale, and a buyer who drives to an empty shop won't come back.

## 2. WhatsApp vs backend
**WhatsApp holds only the conversation:** messages, read-backs, buttons and notifications. It is never
the source of truth. Chats are 1-to-1 with the bot, never a group: groups leak every rate to everyone
and can't be searched. **The backend holds everything with state:** the vendor registry (phone → shop,
district, licence), the rate board, the deals ledger, parsing, matching, expiry, outlier checks, the
audit log and the template scheduler.

## 3. WhatsApp Business limits
Free-form replies are allowed only within **24 hours** of the user's last message. Most of the flow
fits inside that window, because the user has just written to us. Outside it, only **paid,
pre-approved templates** can be sent, and I'd keep them few:
- **Order notice** to a vendor who hasn't written today ("New order: {qty} {product} at ₹{price}.
  Accept / Decline"). This is the critical one.
- **Expiry reminder** ("Your DAP ₹1350 expires tomorrow. Reply SAME to keep"). The vendor's reply also
  reopens the 24-hour window.
- **Daily rate summary:** opt-in only, because it counts as marketing and costs more.

## 4. What stops fake rates
1. **Identity:** only verified numbers can post (dealer licence or GST at sign-up), and a listing
   always goes under the sender's own number, so nobody can post for another shop (built).
2. **Price checks:** before going live, a rate is checked against the cluster median and a plausible
   range (built). Next I'd add a check against the printed MRP: urea's MRP is fixed by the government,
   and DAP's is closely watched under the subsidy scheme.
3. **Freshness:** rates expire after 72 hours (built), and changes per day are capped, so nobody can
   undercut by ₹1 every hour.
4. **Consequences:** the accept step tracks whether vendors honour orders. Those who don't drop in
   ranking, and repeat offenders are suspended.

## 5. Should the buyer see the vendor's name before confirming?
**No. Reveal it on confirmation** (built). Before that, the buyer sees price, stock, district, distance
and a trust badge ("verified, honours 96% of orders"). This keeps the bot neutral, as Gramik promises:
buyers choose on price and distance, not on who they already know. It also stops buyers copying the
name and calling the vendor directly, bypassing the platform. The badge gives the trust a name would.

## 6. One field I'd add: delivery terms
"Pickup only" or "delivers within X km at ₹Y per bag". Buyers pay the **landed price**, and today the
bot has to estimate transport. Exact location belongs in the vendor's profile, set once at sign-up,
but delivery terms change from one listing to the next.

## 7. Three numbers I'd track
1. **Request → deal conversion:** the share of buy requests that become a confirmed deal within 24
   hours. It shows whether the marketplace works. "No match" replies are tracked per cluster as its
   main failure.
2. **Vendor honour rate:** the share of confirmed orders delivered at the listed price and quantity.
   It shows whether rates can be trusted.
3. **Correction rate:** the share of read-backs answered "Nahi", or that needed a follow-up question.
   It is the real-world measure of how well the bot understands messages.

*Cost:* about ₹6–9 per 1,000 messages, because Gemini is called for only 1 in 4 to 4 in 9 messages,
depending on how messy they are. Prompt caching doesn't help yet: our ~1,020-token prompt is below
Gemini's caching minimum (tested twice: 0 cached tokens). It turns on automatically if the prompt grows.
