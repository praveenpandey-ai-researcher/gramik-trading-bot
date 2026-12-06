# Labelling rules for `test_messages.json`

All vendors, buyers, phone numbers, prices and stock in the test set are made up.

## Fields of each message

| Field | Meaning |
|---|---|
| `id` | Unique number |
| `category` | Why the message is in the set: `english`, `hinglish`, `hindi`, `typos`, `two_products`, `per_kg`, `update`, `remove`, `buy`, `price_check`, `confirm`, `tricky` |
| `lang` | Language to reply in: `en`, `hinglish`, `hi` |
| `sender` | The WhatsApp sender's registered name. The parser receives this together with the text. |
| `text` | The message as typed |
| `intent` | `new_listing`, `update`, `remove`, `buy`, `price_check`, `confirm_yes`, `confirm_no`, `other` |
| `vendor` | The expected vendor name (see the rules below) |
| `location` | District named in the message, in its standard spelling, or `null` |
| `items` | One entry per product: `product`, `price`, `qty` |
| `notes` | Optional: why the message is hard |

## Rules

1. **Price is always ₹ per bag.** A per-kg price is converted: DAP × 50, Urea × 45. For example, "DAP 27 rs kilo" is labelled `1350`.
2. **`qty` is in bags.** For a vendor it means stock available. For a buyer it means bags wanted.
3. **`null` means the message doesn't say it.** The parser should return `null` there too, not guess. Defaults, such as the vendor's registered district, are applied later by the bot, not by the parser.
4. **Vendor:**
   - For `new_listing`, `update` and `remove`, the vendor is the shop named in the text if there is one (ids 62 and 63). Otherwise it is the sender.
   - For every other intent, the vendor is `null`.
5. **`update` vs `new_listing`:** a message is labelled `update` only if the text itself signals a change ("ab", "kar do", "change", "update", "badh gaya"). A plain listing is labelled `new_listing`. If that vendor already has a listing, the rate board decides that it replaces it.
6. **Write down what was said, even if it's wrong.** "urea 1350" is labelled `1350` (id 65). Catching implausible prices is the validator's job, not the parser's.
7. **Product not in the catalogue** (for example potash) is labelled `product: null`.
8. **Confirm replies** have no items, unless they carry a correction (id 56).
