# Gramik trading bot: prototype

A chat bot for agri-input trade in UP. Vendors post rates in everyday WhatsApp language ("DAP 1350 me 200 bag
hai, Barabanki"). The bot reads the rate back for confirmation and puts it on its cluster's rate board.
Buyers ask ("urea 250 bag chahiye Lucknow") and get the best 3 options, a split order, or the nearest
cluster that has stock. The deal is confirmed to both sides. The chat runs in a Streamlit
WhatsApp-style simulator.

The one-page design note is in **[NOTE.md](NOTE.md)**.

## Run it

Tested on Python 3.12 (Windows).

```bash
pip install -r requirements.txt

# Optional: a Gemini key for the AI part of the parser.
# Without a key, the bot still works using rules only.
cp .env.example .env        # Windows: copy .env.example .env   (then paste your key in .env)

streamlit run app.py        # the chat simulator -> http://localhost:8501
python -m unittest          # 85 tests: parser rules, rate board, matching, chat
python -m eval.evaluate     # parser accuracy -> eval/results.md
```

The accuracy numbers reproduce **without a key**. Gemini's answers to the test messages are saved in
`eval/llm_cache.json`, so the evaluation needs no API calls and gives the same numbers every time.

### Hosting (Streamlit Community Cloud)

The app runs as-is on [Streamlit Community Cloud](https://share.streamlit.io): main file `app.py`,
Python 3.12. The Gemini key goes in the app's **Secrets** box, never in the repo:

```toml
GEMINI_API_KEY = "your-key"
LLM_DAILY_LIMIT = "500"   # optional: max Gemini calls per day, then rules only (default 500)
```

Every visitor gets their own fresh demo board. Past the daily limit, the bot keeps working on rules
only, so a public link can't run up costs (500 calls ≈ ₹11 a day at most).

### Demo script (the screen recording follows this)

| Step | Phone | Type |
|---|---|---|
| New listing | Phone 1: Ramesh | `DAP 1350 me 200 bag hai, Barabanki` → **Haan** |
| Update | Phone 1: Ramesh | `DAP ka rate ab 1340 kar do` → **Haan** |
| Split order | Phone 2: Anil | `250 bag DAP chahiye lucknow` → **Haan** (the order appears on Ramesh's phone too) |
| No match | Phone 2 → Mohan (Ayodhya) | `Ayodhya me 200 bori urea chahiye` |
| Hindi | Phone 1 → Verma | `यूरिया 6 रुपये किलो, 300 बोरी` |

Tick **"Show what the bot understood"** in the sidebar to see the parsed fields under each message.

## How it works

| Part | Files | In one line |
|---|---|---|
| 1. Reading messages | `gramik/normalise.py`, `rules_parser.py`, `llm_parser.py`, `validate.py`, `parser.py` | Hybrid: rules first, Gemini only when the rules are unsure |
| 2. Rate board | `gramik/clusters.py`, `board.py` | SQLite; one listing per vendor per product; 72 h expiry; outlier flag |
| 3. Matching | `gramik/matching.py` | Ranked by landed price; splits use the fewest vendors; nearest cluster as a fallback |
| 4. Chat | `gramik/bot.py`, `replies.py`, `app.py` | Read-back before going live; replies in the user's language; deal sent to both sides |
| Data and evaluation | `data/`, `eval/`, `tests/` | 116 labelled messages, accuracy reports, 85 tests |
| Shared | `gramik/catalogue.py`, `demo.py`, `config.py` | Products, districts, word lists; demo users; settings |

### 1. Reading messages
1. **Clean up (code).** Number words become digits ("saade terah sau" → 1350), as do Hindi digits
   (१३४०), "1,330/-" and "₹27/kg".
2. **Rules.** Products and districts are matched from a catalogue of spellings, Hindi forms and typos
   (with a fuzzy match for unlisted typos). Intent comes from keywords. A number is classed as price
   or quantity from the words around it ("200 **bag**", "1350 **me**", "27 rs **kilo**").
3. **Validate.** The product must be known, the price must be in a sensible range, and nothing may be
   missing. If the rules were unsure or a check fails → **Gemini 3.5 Flash-Lite** with a fixed JSON
   schema. If Gemini is unavailable, the bot keeps the rules' answer.
4. **Code does the maths.** Gemini copies the price as written plus its unit, and code converts
   per-kg to per-bag (DAP × 50, urea × 45). In testing, Gemini read "saade terah sau" as 1300, so
   number words and arithmetic stay in code.

**Why an LLM and not rules only?** On unseen messages, rules alone got 72% fully right. They break on
phrasing nobody listed ("150 bag ki **zarurat** hai", "**Diammonium** 1342"). **Why not the LLM
only?** It costs about 4× more, is slower, and stops working when the API is down. The hybrid gets most
of the accuracy for a quarter of the cost.

### 2. Rate board
**Clusters are built around hubs.** Each district joins its nearest trading hub:

| Cluster | Districts |
|---|---|
| Lucknow | Lucknow, Barabanki, Raebareli |
| Kanpur | Kanpur, Unnao (19 km from Kanpur) |
| Sitapur | Sitapur, Hardoi |
| Ayodhya | Ayodhya (more than 100 km from the others) |

- **Why not one cluster per district?** Every vendor would be 0 km from the buyer, so distance
  couldn't help rank the options.
- **Why not k-means?** There is no real data to learn from, the groups could change between runs, and
  it's hard to explain.

The board **guarantees**:
- one listing per vendor per product (a database rule)
- partial updates (price only, or stock only)
- removal on "khatam" (after the vendor confirms), or when stock reaches 0
- 72-hour expiry (expired rates are never shown or sold)
- deals that reduce stock in one transaction, so 10 buyers racing for 80 bags sell exactly 80
  (tested)
- split orders that are all-or-nothing
- a flag on any price more than 10% from the cluster median

### 3. Matching
- **Ranking:** vendors who can supply the full quantity come first. Then the lowest **landed price**
  (price + about ₹0.15 per bag per km of transport), then the shortest distance, then the earliest
  listing. That last tie-break doesn't depend on who the vendor is, so the bot favours no one.
- **Splits:** if nobody alone has enough, the order is split using the **fewest vendors**, then the
  cheapest. A 0.5% saving isn't worth a third phone call and pickup.
- **Nothing in the cluster:** the bot points to the nearest cluster that actually has the product.

### 4. Chat
- **Read-back before anything goes live,** showing the area's rate range or a warning about the price.
  Corrections work: "nahi rate 1340 hai" and "galat, 250 bori hai". Repeating the same details
  ("DAP 1350 ✅ confirm…") counts as yes.
- **Removals ask first** ("DAP listing hata dein? Haan / Nahi"), so a misread message can never
  delete a live listing. "meri listing hata do" offers to remove all of them.
- **Follow-up questions** when something is missing ("Kitne bag hai?").
- **Replies in English, Hinglish or Hindi,** matching the person's last message.
- **Vendor names stay hidden** until the deal is confirmed (see NOTE.md §5).
- **Listings are always posted under the sender's own name.**

## Accuracy

116 hand-labelled messages in three sets, with the labelling rules in [data/LABELS.md](data/LABELS.md):
- **66 "dev" messages** ([data/test_messages.json](data/test_messages.json)): English, Hinglish,
  Hindi, typos, two products in one message, prices per kg, updates, removals, buys, price checks,
  yes/no replies and tricky cases.
- **32 "held-out" messages** ([data/heldout_messages.json](data/heldout_messages.json)), written
  *after* the rules were frozen.

- **18 "author" messages** ([data/my_messages.json](data/my_messages.json)), written by me.

### First run: the honest, unseen numbers

These are from the first time each set met the parser. The held-out set and my set were both unseen
by the code at that point.

| Every field right | Rules only | LLM only | **Hybrid** | Hybrid LLM calls |
|---|---|---|---|---|
| Held-out (32) | 72% | 100% | **94%** | 8 of 32 |
| Mine (18) | 61% | 72% | **72%** | 8 of 18 |

Per field on the held-out set, the hybrid got:
- 100% on intent, product, location and vendor
- 93% on price and on quantity

### Fixes made after those runs

| Problem found | Fix |
|---|---|
| "यूरिया 270 रु बोरी, स्टॉक 300": price and quantity swapped, and nothing flagged it | Learned "रु" and "स्टॉक". When a number is placed only by its size and the price and quantity could be swapped, the message now goes to Gemini. |
| "galat hai, 250 bori hai": number in a "no" reply read as a price | Numbers in a "no" reply are classed with the same rules as any other number |
| "qty 4000kg": quantity given in kg | Converted to bags (4000 ÷ 50 = 80), in the rules and in Gemini's answer |
| "vendor a ka dap khatam ho gya kya": another vendor's stock read as the sender removing their own | Removal phrased as a question goes to Gemini. Gemini is told that remove means the sender's *own* stock. The chat now asks before any removal. |
| "DAP 1350 ✅ confirm…": repeating the listing read as a new listing | In the chat, repeating the same details during a read-back counts as yes |
| "meri listing hata do": no product named | The chat offers to remove all the sender's listings, after confirming |

My first rewrite of the Gemini instructions (v2) made things *worse*: Gemini started dropping product
names from removals, and LLM-only fell from 100% to 94%. v3 removed the line that caused it. Both
versions are recorded in `gramik/llm_parser.py`.

### After the fixes

Since the fixes were made after seeing these messages, the sets are no longer unseen. Read these as
"the gaps are closed", not as fresh accuracy.

| Every field right | Rules only | LLM only | **Hybrid** | Hybrid LLM calls |
|---|---|---|---|---|
| Dev (66) | 100% | 100% | **100%** | 5 of 66 |
| Held-out (32) | 78% | 100% | **100%** | 8 of 32 |
| Mine (18) | 67% | 89% | **89%** | 8 of 18 |

The 2 messages still marked wrong in my set both depend on context:
- **"DAP 1350 ✅ confirm…"** is a "yes" only if the bot just read that listing back. Read on its own,
  the parser treats it as a new listing. That's the safer reading, and the chat handles it correctly
  in context.
- **"Vendor D ne jo rate diya tha wo abhi valid h kya"** is labelled a price check. Gemini calls it
  "other". Both are defensible.

The dev set's 100% means little, because the rules were written while looking at those messages.
The full reports, with every mistake, are in [eval/results.md](eval/results.md) (now) and
[eval/results_before_fixes.md](eval/results_before_fixes.md) (first run).

## Cost

| | Rules only | LLM only | Hybrid |
|---|---|---|---|
| Per 1,000 messages | ₹0 | ~₹22 | **~₹6–9** |

The hybrid figure depends on how messy the messages are. Gemini was needed for 1 in 4 of the
held-out messages, and for 4 in 9 of mine. Each Gemini call uses about 1,020 tokens in and 75 out.
The prices are Gemini 3.5 Flash-Lite's list prices ($0.15 per million input tokens, $1.25 per million
output tokens), converted at an assumed ₹90 per dollar.

Prompt caching was tested twice, at 880 and at 1,016 input tokens, and gave 0 cached tokens both
times: the prompt is still below Gemini's caching minimum.

## Assumptions
- **Products:** only DAP (50 kg bag) and urea (45 kg bag). The price ranges used for sanity checks
  are DAP ₹1,100–1,700 and urea ₹220–340.
- **Districts:** 8 districts around Lucknow, with straight-line distances between district
  headquarters. The 4 hubs are my choice.
- **Transport:** about ₹0.15 per bag per km (truck freight of roughly ₹3 per tonne per km).
- **Expiry:** 72 hours, because the brief says rates change every few days.
- **Users and stock:** everyone can both buy and sell. A user's registered district is used when a
  message doesn't name one.
- **Deals:** a deal is confirmed as soon as the buyer picks, as the brief describes. In production,
  the vendor should accept first (NOTE.md §1).
- **Made-up data:** all names, numbers and messages are invented.

## Known limitations
- The outlier check compares against listings already on the board, so the first vendors in an empty
  cluster are only range-checked. Flags aren't recalculated when other prices move.
- Vendors in the same district all count as 0 km from each other.
- A buy request for two products is handled one product at a time.
- Conversations and the demo board live in memory and reset when the app restarts.
- All 116 test messages were written by the two of us (Claude and me). Messages from real vendors
  and retailers would be the real test.
- The parser reads each message on its own. Some meanings depend on the conversation (a "✅" that
  repeats a listing); the chat handles those, but the parser score can't credit them.

## Where AI tools were used
- **Code:** generated with Claude (Anthropic), through Claude Code. This includes the unit tests, the
  dev and held-out test messages, and first drafts of this README and NOTE.md.
- **Test messages I framed:** the 18 messages in `data/my_messages.json`, each with what it means and
  what it tests. Claude turned my descriptions into the formal labels.
- **Technology and design decisions are mine.** Claude laid out the options and trade-offs, and I chose:
  - a hybrid parser (rules first, LLM when unsure) over rules only or an LLM only
  - Gemini as the LLM
  - DAP and urea only, and 8 districts around Lucknow
  - Streamlit for the chat simulator
  - not adding prompt caching, after we measured that it gives no saving at this prompt size
- **At runtime,** Gemini 3.5 Flash-Lite runs inside the parser for messages the rules can't handle.
