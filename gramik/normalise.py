"""
Step 1 of parsing: clean up a raw WhatsApp message so numbers and words are easy to read.

    "DAP saade terah sau me 200 bag"  ->  "dap 1350 me 200 bag"
    "डीएपी १३४० में ९० बोरी"            ->  "डीएपी 1340 में 90 बोरी"
    "Shukla: DAP 1,330/-"             ->  "shukla: dap 1330"
    "₹26.8/kg"                        ->  "rs 26.8 per kg"
    "100-100 bag"                     ->  "100 each bag"

Both the rules parser and the LLM parser read the normalised text.
(Tested: Gemini read "saade terah sau" as 1300, so number words are converted here, in code.)
"""

import re

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Hindi number words that appear before "sau" (hundred) / "hazaar" (thousand).
_UNITS = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5,
    "chhe": 6, "chah": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "gyarah": 11, "barah": 12, "baarah": 12, "terah": 13, "tera": 13, "chaudah": 14,
    "pandrah": 15, "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20,
}
_FRACTION = {"saade": 0.5, "sade": 0.5, "saadhe": 0.5, "sava": 0.25, "sawa": 0.25,
             "paune": -0.25, "pone": -0.25}
_MULTIPLIER = {"sau": 100, "hazaar": 1000, "hazar": 1000, "hajar": 1000}

_UNIT_RE = "|".join(_UNITS)
_FRAC_RE = "|".join(_FRACTION)
_MULT_RE = "|".join(_MULTIPLIER)


def _words_to_number(text):
    """'saade terah sau' -> 1350, 'dhai sau' -> 250, 'do sau' -> 200."""
    def special(m):  # dhai = 2.5, dedh = 1.5
        base = 2.5 if m.group(1) == "dhai" else 1.5
        return str(int(base * _MULTIPLIER[m.group(2)]))

    def regular(m):
        frac, unit, mult = m.group(1), m.group(2), m.group(3)
        value = (_UNITS[unit] + _FRACTION.get(frac, 0)) * _MULTIPLIER[mult]
        return str(int(value))

    text = re.sub(rf"\b(dhai|dedh)\s+({_MULT_RE})\b", special, text)
    text = re.sub(rf"\b(?:({_FRAC_RE})\s+)?({_UNIT_RE})\s+({_MULT_RE})\b", regular, text)
    return text


def normalise(text):
    t = text.translate(_DEVANAGARI_DIGITS).lower()
    t = re.sub(r"(\d),(\d{3})\b", r"\1\2", t)          # 1,330 -> 1330
    t = t.replace("/-", " ")                            # 1330/- -> 1330
    t = t.replace("₹", " rs ")                          # ₹1350 -> rs 1350
    t = re.sub(r"\brs\.", "rs", t)
    t = re.sub(r"/\s*(kg|kilo)\b", r" per \1", t)       # 26.8/kg -> 26.8 per kg
    t = re.sub(r"/\s*(bag|bori)\b", r" per \1", t)      # 270/bag -> 270 per bag
    t = _words_to_number(t)
    t = re.sub(r"\b(\d+)\s*-\s*\1\b", r"\1 each", t)    # 100-100 -> 100 each
    # split letters from digits: dap1350 -> dap 1350, 200bag -> 200 bag, 45kg -> 45 kg
    t = re.sub(r"(?<=[a-zऀ-ॿ])(?=\d)", " ", t)
    t = re.sub(r"(?<=\d)(?=[a-zऀ-ॿ])", " ", t)
    return re.sub(r"\s+", " ", t).strip()


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    cases = [
        ("DAP saade terah sau me 200 bag", "dap 1350 me 200 bag"),
        ("DAP dhai sau bori chahiye", "dap 250 bori chahiye"),
        ("do sau bori", "200 bori"),
        ("DAP ka rate ab 1360 kar do", "dap ka rate ab 1360 kar do"),   # 'do' alone stays a word
        ("डीएपी १३४० में ९० बोरी", "डीएपी 1340 में 90 बोरी"),
        ("Shukla: DAP 1,330/-, 80 bag", "shukla: dap 1330 , 80 bag"),
        ("DAP ₹26.8/kg", "dap rs 26.8 per kg"),
        ("rate 270/bag", "rate 270 per bag"),
        ("100-100 bag", "100 each bag"),
        ("dap 1335 - 100 bori", "dap 1335 - 100 bori"),                # different numbers: untouched
        ("dap1350 me 200bag, Urea 45kg", "dap 1350 me 200 bag, urea 45 kg"),
    ]
    failed = 0
    for raw, want in cases:
        got = normalise(raw)
        ok = got == want
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {raw!r:40} -> {got!r}" + ("" if ok else f"   want {want!r}"))
    print(f"\n{len(cases) - failed}/{len(cases)} passed")
    sys.exit(1 if failed else 0)
