"""
Every message the bot sends, in three languages: English (en), Hinglish, Hindi (hi).
The bot replies in the language of the person's last message.
Kept short on purpose: people read these on a phone, often between customers.
"""

from gramik.catalogue import LOCATIONS, PRODUCTS

T = {
    # ---- listing read-back and confirmation
    "confirm_q": {
        "en": "Is this correct? Yes / No",
        "hinglish": "Sahi hai? Haan / Nahi",
        "hi": "सही है? हाँ / नहीं"},
    "update_prefix": {"en": "Update:", "hinglish": "Update:", "hi": "अपडेट:"},
    "replaces": {
        "en": "(replaces your current ₹{price}, {qty} {bag})",
        "hinglish": "(purani ₹{price}, {qty} {bag} wali listing hat jayegi)",
        "hi": "(पुरानी ₹{price}, {qty} {bag} वाली लिस्टिंग हट जाएगी)"},
    "flag_median": {
        "en": "⚠️ Others near you ask about ₹{median}. Please check your rate.",
        "hinglish": "⚠️ Aapke area me baaki log ₹{median} ke aas-paas le rahe hain. Rate check kar lijiye.",
        "hi": "⚠️ आपके इलाके में बाकी लोग ₹{median} के आस-पास ले रहे हैं। रेट जाँच लें।"},
    "flag_range": {
        "en": "⚠️ ₹{price} looks unusual for {product}. Please check.",
        "hinglish": "⚠️ {product} ke liye ₹{price} alag lag raha hai. Check kar lijiye.",
        "hi": "⚠️ {product} के लिए ₹{price} अलग लग रहा है। जाँच लें।"},
    "area_rate": {
        "en": "ℹ️ Area rate: ₹{low}–{high} (median ₹{median}).",
        "hinglish": "ℹ️ Area rate: ₹{low}–{high} (median ₹{median}).",
        "hi": "ℹ️ इलाके का रेट: ₹{low}–{high} (बीच का ₹{median})।"},
    "live": {
        "en": "✅ Live on the {cluster} rate board.",
        "hinglish": "✅ {cluster} rate board par live ho gaya.",
        "hi": "✅ {cluster} रेट बोर्ड पर लाइव हो गया।"},
    "updated": {
        "en": "✅ Updated on the {cluster} rate board.",
        "hinglish": "✅ {cluster} rate board par update ho gaya.",
        "hi": "✅ {cluster} रेट बोर्ड पर अपडेट हो गया।"},
    "cancelled": {
        "en": "OK, cancelled. Send the correct details.",
        "hinglish": "Theek hai, cancel. Sahi details bhejiye.",
        "hi": "ठीक है, रद्द। सही जानकारी भेजें।"},
    "removed": {
        "en": "🗑️ {product} listing removed.",
        "hinglish": "🗑️ {product} listing hata di.",
        "hi": "🗑️ {product} लिस्टिंग हटा दी।"},
    "no_listing": {
        "en": "You have no live {product} listing.",
        "hinglish": "Aapki {product} ki koi listing nahi hai.",
        "hi": "आपकी {product} की कोई लिस्टिंग नहीं है।"},
    "no_listings": {
        "en": "You have no live listings.",
        "hinglish": "Aapki koi listing nahi hai.",
        "hi": "आपकी कोई लिस्टिंग नहीं है।"},
    "remove_q": {
        "en": "Remove your {what} listing? Yes / No",
        "hinglish": "Aapki {what} listing hata dein? Haan / Nahi",
        "hi": "आपकी {what} लिस्टिंग हटा दें? हाँ / नहीं"},
    "remove_all_q": {
        "en": "Remove all your listings ({what})? Yes / No",
        "hinglish": "Aapki saari listing ({what}) hata dein? Haan / Nahi",
        "hi": "आपकी सारी लिस्टिंग ({what}) हटा दें? हाँ / नहीं"},
    "kept": {
        "en": "OK, your listing stays as it is.",
        "hinglish": "Theek hai, listing waisi hi rahegi.",
        "hi": "ठीक है, लिस्टिंग वैसी ही रहेगी।"},

    # ---- follow-up questions
    "ask_qty_sell": {"en": "How many bags do you have?", "hinglish": "Kitne bag hai?", "hi": "कितनी बोरी है?"},
    "ask_qty_buy": {"en": "How many bags do you need?", "hinglish": "Kitne bag chahiye?", "hi": "कितनी बोरी चाहिए?"},
    "ask_price": {"en": "What is your rate per bag?", "hinglish": "Rate kya hai (per bag)?", "hi": "रेट क्या है (प्रति बोरी)?"},
    "ask_price_qty": {
        "en": "Send your rate per bag and number of bags.",
        "hinglish": "Rate aur kitne bag, dono bhejiye.",
        "hi": "रेट और कितनी बोरी, दोनों भेजें।"},
    "ask_district": {"en": "Which district?", "hinglish": "Kaun sa district?", "hi": "कौन सा ज़िला?"},
    "only_products": {
        "en": "Right now we only trade DAP and Urea.",
        "hinglish": "Abhi sirf DAP aur Urea ka kaam hai.",
        "hi": "अभी सिर्फ डीएपी और यूरिया का काम है।"},
    "one_product": {
        "en": "Doing {product} first. Send the other product in a new message.",
        "hinglish": "Pehle {product}. Doosra maal alag message me bhejiye.",
        "hi": "पहले {product}। दूसरा माल अलग संदेश में भेजें।"},

    # ---- buying
    "options_head": {
        "en": "{product} {qty} bags near {district}. Best options:",
        "hinglish": "{product} {qty} bag, {district} ke paas. Sabse acche:",
        "hi": "{product} {qty} बोरी, {district} के पास। सबसे अच्छे:"},
    "option_line": {
        "en": "{n}. ₹{price} · {stock} bags · {place}",
        "hinglish": "{n}. ₹{price} · {stock} bag · {place}",
        "hi": "{n}. ₹{price} · {stock} बोरी · {place}"},
    "pick": {
        "en": "Reply with the option number.",
        "hinglish": "Option number bhejiye.",
        "hi": "विकल्प नंबर भेजें।"},
    "split_head": {
        "en": "Nobody has {qty} bags alone. Split order:",
        "hinglish": "Akele kisi ke paas {qty} bag nahi. Baant ke:",
        "hi": "अकेले किसी के पास {qty} बोरी नहीं। बाँटकर:"},
    "partial_head": {
        "en": "Only {have} bags near {district}:",
        "hinglish": "{district} ke paas sirf {have} bag hai:",
        "hi": "{district} के पास सिर्फ {have} बोरी है:"},
    "split_line": {
        "en": "• {qty} bags × ₹{price} · {place}",
        "hinglish": "• {qty} bag × ₹{price} · {place}",
        "hi": "• {qty} बोरी × ₹{price} · {place}"},
    "rest_nearest": {
        "en": "For the other {short}: nearest is {cluster} area ({district}, {km} km), from ₹{price}.",
        "hinglish": "Baaki {short} ke liye: sabse paas {cluster} area ({district}, {km} km), ₹{price} se.",
        "hi": "बाकी {short} के लिए: सबसे पास {cluster} इलाका ({district}, {km} किमी), ₹{price} से।"},
    "total_confirm": {
        "en": "Total ₹{total}. Confirm? Yes / No",
        "hinglish": "Kul ₹{total}. Pakka karein? Haan / Nahi",
        "hi": "कुल ₹{total}। पक्का करें? हाँ / नहीं"},
    "no_match": {
        "en": "No {product} near {district} right now.",
        "hinglish": "Abhi {district} ke paas {product} nahi hai.",
        "hi": "अभी {district} के पास {product} नहीं है।"},
    "nearest": {
        "en": "Nearest: {cluster} area ({district}, {km} km), {vendors} seller(s), from ₹{price}, {stock} bags.",
        "hinglish": "Sabse paas: {cluster} area ({district}, {km} km), {vendors} vendor, ₹{price} se, {stock} bag.",
        "hi": "सबसे पास: {cluster} इलाका ({district}, {km} किमी), {vendors} विक्रेता, ₹{price} से, {stock} बोरी।"},
    "nowhere": {
        "en": "No {product} available anywhere right now. Please try later.",
        "hinglish": "Abhi kahin bhi {product} nahi hai. Thodi der baad poochiye.",
        "hi": "अभी कहीं भी {product} नहीं है। थोड़ी देर बाद पूछें।"},

    # ---- deal
    "deal_buyer": {"en": "✅ Deal confirmed!", "hinglish": "✅ Deal pakki!", "hi": "✅ सौदा पक्का!"},
    "deal_buyer_line": {
        "en": "• {vendor} ({district}): {qty} bags × ₹{price} = ₹{total}",
        "hinglish": "• {vendor} ({district}): {qty} bag × ₹{price} = ₹{total}",
        "hi": "• {vendor} ({district}): {qty} बोरी × ₹{price} = ₹{total}"},
    "deal_total": {
        "en": "Total ₹{total}. The seller will contact you.",
        "hinglish": "Kul ₹{total}. Vendor aapse sampark karenge.",
        "hi": "कुल ₹{total}। विक्रेता आपसे संपर्क करेंगे।"},
    "deal_vendor": {
        "en": "🛒 New order: {buyer} ({district}), {product} {qty} bags × ₹{price} = ₹{total}. Stock left: {left}.",
        "hinglish": "🛒 Naya order: {buyer} ({district}), {product} {qty} bag × ₹{price} = ₹{total}. Bacha stock: {left} bag.",
        "hi": "🛒 नया ऑर्डर: {buyer} ({district}), {product} {qty} बोरी × ₹{price} = ₹{total}। बचा स्टॉक: {left} बोरी।"},
    "deal_failed": {
        "en": "Sorry, stock just changed ({reason}). Please ask again.",
        "hinglish": "Maaf kijiye, stock abhi badal gaya ({reason}). Dobara poochiye.",
        "hi": "माफ़ कीजिए, स्टॉक अभी बदल गया ({reason})। दोबारा पूछें।"},

    # ---- price check
    "price_line": {
        "en": "{product} near {district}: ₹{low}–{high}, {vendors} seller(s). Cheapest ₹{best} · {place}.",
        "hinglish": "{district} ke paas {product}: ₹{low}–{high}, {vendors} vendor. Sabse sasta ₹{best} · {place}.",
        "hi": "{district} के पास {product}: ₹{low}–{high}, {vendors} विक्रेता। सबसे सस्ता ₹{best} · {place}।"},
    "price_none": {
        "en": "No {product} rates near {district} right now.",
        "hinglish": "Abhi {district} ke paas {product} ka rate nahi hai.",
        "hi": "अभी {district} के पास {product} का रेट नहीं है।"},

    # ---- misc
    "help": {
        "en": "I help you sell or buy DAP and Urea. Try: \"DAP 1350, 200 bags\" or \"Need 100 bags urea\".",
        "hinglish": "Main DAP aur Urea bechne-khareedne me madad karta hoon. Jaise: \"DAP 1350 me 200 bag hai\" "
                    "ya \"urea 100 bag chahiye\".",
        "hi": "मैं डीएपी और यूरिया बेचने-खरीदने में मदद करता हूँ। जैसे: \"डीएपी 1350 में 200 बोरी है\" "
              "या \"यूरिया 100 बोरी चाहिए\"।"},
    "nothing_pending": {
        "en": "Nothing to confirm right now.",
        "hinglish": "Abhi confirm karne ko kuch nahi hai.",
        "hi": "अभी पक्का करने को कुछ नहीं है।"},
}


def say(key, lang, **kw):
    return T[key].get(lang, T[key]["hinglish"]).format(**kw)


# ---- names and numbers in the right language
_PRODUCT_HI = {"DAP": "डीएपी", "UREA": "यूरिया"}
_PRODUCT_EN = {"DAP": "DAP", "UREA": "Urea"}
_DISTRICT_HI = {d: next(a for a in info["aliases"] if not a.isascii()) for d, info in LOCATIONS.items()}


def product_name(product, lang):
    return _PRODUCT_HI[product] if lang == "hi" else _PRODUCT_EN[product]


def district_name(district, lang):
    return _DISTRICT_HI.get(district, district) if lang == "hi" else district


def bag_word(lang):
    return {"en": "bags", "hinglish": "bag", "hi": "बोरी"}.get(lang, "bag")


def bag_kg(product, lang):
    return f"{PRODUCTS[product]['bag_kg']} किलो" if lang == "hi" else f"{PRODUCTS[product]['bag_kg']}kg"


def km_word(lang):
    return "किमी" if lang == "hi" else "km"


def rs(x):
    """Per-bag price: 1350 -> '1350', 265.5 -> '265.5'."""
    return str(int(x)) if float(x) == int(x) else f"{x:.2f}".rstrip("0").rstrip(".")


def inr(x):
    """Totals in Indian grouping: 336500 -> '3,36,500'."""
    s = str(int(round(x)))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])
