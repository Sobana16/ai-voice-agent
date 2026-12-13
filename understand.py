"""Turns one customer utterance into {intents, fields, language}.
Rules always run; the LLM (when configured) adds to and overrides them."""
import json, re
import llm

TAMIL = re.compile(r"[஀-௿]")
TANGLISH = re.compile(r"\b(enaku|enakku|venum|vendum|illa|illai|aama|seri|sollunga|pesunga|naalaiku|nalaiku|ungaluku|irukka|evlo|venda|vendam)\b", re.I)

NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "ஒரு": 1, "ஒன்": 1, "ஒண்ணு": 1, "ரெண்டு": 2, "இரண்டு": 2, "டூ": 2,
             "மூணு": 3, "மூன்று": 3, "த்ரீ": 3, "நாலு": 4, "நான்கு": 4, "onnu": 1, "rendu": 2, "moonu": 3, "naalu": 4}
NUM = r"(\d+(?:\.\d+)?|" + "|".join(sorted(NUM_WORDS, key=len, reverse=True)) + r")"
BHK = re.compile(NUM + r"\s*-?\s*(?:bhk|b h k|bedrooms?|பிஎச்கே|பி ஹெச் கே|பெட்ரூம்)", re.I)
MONEY = re.compile(r"(\d+(?:\.\d+)?)\s*(crores?|cr\b|கோடி|lakhs?|lacs?|லட்சம்|latcham|lakhsham)", re.I)
NEG_BEFORE = re.compile(r"\b(not|no more|instead of|don't want|dont want)\s*(a\s+|the\s+)?$", re.I)
NEG_AFTER = re.compile(r"^\s*(வேண்டாம்|வேணாம்|இல்ல|venda|vendam|venaam|illa\b|is not|not needed)", re.I)
TIME = re.compile(r"((?:today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekend|next week|morning|afternoon|evening|"
                  r"இன்னைக்கு|நாளைக்கு|நாளை|காலை|மதியம்|சாயங்காலம்|மாலை|naalaiku|nalaiku)(?:\s+(?:morning|afternoon|evening|காலை|மதியம்|சாயங்காலம்|மாலை))?"
                  r"(?:\s*(?:at|after|around|by)?\s*\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.|o'clock|மணி(?:க்கு)?)?)?"
                  r"|(?:at|after|around)\s+\d{1,2}(?::\d\d)?\s*(?:am|pm|o'clock)?|\d{1,2}(?::\d\d)?\s*(?:am|pm|மணிக்கு))", re.I)

INTENTS = {
    "dnc": r"(do not|don't|dont|stop) (call|calling)|remove my number|கால் பண்ணாதீங்க|call pannadheenga",
    "wrong_number": r"wrong number|ராங் நம்பர்|தப்பான நம்பர்",
    "not_interested": r"not interested|no interest|interest ?இல்ல|interest illa|வேண்டாம்ங்க|ஆர்வம் இல்ல|விருப்பம் இல்ல|இன்ட்ரஸ்ட் இல்ல",
    "busy": r"\b(busy|driving|in a meeting|call (me )?(back|later))\b|பிஸி|அப்புறம் (கால்|பேச)|busy ah",
    "human": r"(talk|speak) (to|with) (a |an )?(human|person|agent|manager|someone)|real person|மேனேஜர் கிட்ட",
    "bye": r"\b(bye|goodbye|that's all|thats all)\b|போதும்|அவ்வளவுதான்",
    "yes": r"^\W*(yes|yeah|yep|correct|right|sure|ok|okay|confirm|aama|seri|ஆமா\w*|ஆமாம்|சரி\w*|கரெக்ட்)\b|^\W*(ஆமா|சரி|கரெக்ட்)",
    "no": r"^\W*(no\b|nope|illa\b|இல்ல|இல்லை|வேண்டாம்)",
}
CHANGE = re.compile(r"\b(actually|instead|change|changed|rather|make it|now i|i meant|sorry|correction|maathi\w*|mathi\w*)\b|மாத்த|மாத்தி|உண்மையில|பதிலா|இப்போ", re.I)
QUESTION = re.compile(r"\?|^\s*(what|who|where|when|why|how|do you|does|can you|is there|are you)\b|\b(என்ன|எங்க|எப்போ|எவ்வளவு|இருக்கா|உண்டா|yaar|enna|enga|evlo|irukka)\b|இருக்கா|உண்டா", re.I)
INTEREST = [("low", r"just (looking|checking|enquir|browsing)|not sure|maybe later|சும்மா|பாத்துட்டு"),
            ("high", r"very interested|site visit|urgent|immediately|this month|ready to (buy|book)|book (it|now)|ரொம்ப interest|உடனே|சைட் விசிட்|பார்க்க வர")]


def num(t):
    return float(NUM_WORDS.get(t.lower(), t) if not t[0].isdigit() else t)


def pick(matches, text):
    """Last value the customer did not negate ('not 2 BHK, 3 BHK')."""
    good = [m for m in matches if not NEG_BEFORE.search(text[:m.start()]) and not NEG_AFTER.search(text[m.end():])]
    return good[-1] if good else None


def language_of(text, current):
    if re.search(r"(speak|talk|switch).{0,12}english|in english|english ?(la|ல) |இங்கிலீஷ்|ஆங்கிலத்தில", text, re.I):
        return "en"
    if re.search(r"(speak|talk|switch).{0,12}tamil|in tamil|tamil ?(la|le)\b|தமிழ்", text, re.I):
        return "ta"
    if TAMIL.search(text) or TANGLISH.search(text):
        return "ta"
    if len(re.findall(r"[A-Za-z]+", text)) >= 3:
        return "en"
    return current          # "ok", "3 BHK" and numbers do not flip the language


def by_rules(text, cfg, expected, current_lang):
    low = text.lower().strip()
    fields, intents = {}, [k for k, p in INTENTS.items() if re.search(p, low, re.I)]

    m = pick(list(BHK.finditer(low)), low)
    if m:
        fields["requirement"] = f"{int(num(m.group(1)))} BHK"
    elif expected == "requirement":
        m = re.fullmatch(r"\W*" + NUM + r"\W*", low)
        if m and 1 <= num(m.group(1)) <= 4:
            fields["requirement"] = f"{int(num(m.group(1)))} BHK"

    m = pick(list(MONEY.finditer(low)), low)
    if m:
        unit = m.group(2).lower()
        fields["budget"] = round(float(m.group(1)) * (100 if unit.startswith(("cr", "கோ")) else 1), 2)
    elif expected == "budget":
        m = re.fullmatch(r"\D*?(\d{2,3})\D*", low)
        if m:
            fields["budget"] = float(m.group(1))

    aliases = {"velachery": "வேளச்சேரி", "omr": "ஓஎம்ஆர்", "tambaram": "தாம்பரம்", "porur": "போரூர்", "anna nagar": "அண்ணா நகர்"}
    places = list(cfg["locations"]) + ["Adyar", "Guindy", "T Nagar", "Medavakkam", "Ambattur", "Coimbatore", "Madurai", "Bangalore"]
    found = []
    for p in places:
        for form in filter(None, [p.lower(), aliases.get(p.lower())]):
            found += [(h, p) for h in re.finditer(re.escape(form), low)]
    found.sort(key=lambda x: x[0].start())
    ok = pick([h for h, _ in found], low)
    if ok and not any(k in low for k in ("office", "ஆபீஸ்")):
        fields["location"] = next(p for h, p in found if h is ok)

    m = (re.search(r"(?:my name is|my name's|this is|call me|என் பேர்|என் பெயர்|en peru|en per)\s+([A-Za-z஀-௿]{2,20})", text, re.I)
         or re.search(r"^\W*(?:i am|i'm|naan|நான்)\s+([A-Z][a-z]{2,20})\W*$", text))
    if m:
        fields["name"] = m.group(1).title()
    elif expected == "name" and not intents and not QUESTION.search(low):
        w = re.sub(r"[^A-Za-z஀-௿ ]", "", text).split()
        stop = {"hello", "hi", "hey", "what", "hmm", "haan", "bhk", "vanakkam", "வணக்கம்", "ஹலோ", "okay", "ok"}
        if 1 <= len(w) <= 2 and not fields and not re.search(r"\d", text) and not stop & {x.lower() for x in w}:
            fields["name"] = " ".join(w).title()

    t = TIME.search(low)
    if t and (expected == "callback_time" or "busy" in intents or re.search(r"call|கால்|koopidu|பேசலாம்", low)):
        fields["callback_time"] = t.group(1).strip()

    for level, pat in INTEREST:
        if re.search(pat, low, re.I):
            fields["interest"] = level
    if QUESTION.search(low):
        intents.append("question")
    if CHANGE.search(low):
        intents.append("change")
    return {"intents": intents, "fields": fields, "language": language_of(text, current_lang)}


PROMPT = """You read one utterance from a phone call with a Chennai real-estate company. It may be English, Tamil or Tanglish.
Return only JSON: {"intents": [...], "fields": {...}, "language": "en"|"ta"}
intents, any of: yes, no, change, question, not_interested, busy, dnc, wrong_number, human, bye
fields, only what THIS utterance states: name, requirement ("N BHK"), location, budget (number in lakhs), interest (high|medium|low), callback_time (string).
Never guess. "change" means the customer is deliberately correcting an earlier answer."""


def understand(text, cfg, expected, current_lang, known):
    out = by_rules(text, cfg, expected, current_lang)
    out["engine"] = "rules"
    if llm.enabled():
        try:
            raw = llm.chat(PROMPT, json.dumps({"agent_just_asked_for": expected, "already_known": known, "utterance": text}, ensure_ascii=False), True)
            data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
            for k, v in (data.get("fields") or {}).items():
                if k in ("name", "requirement", "location", "callback_time") and isinstance(v, str) and v.strip():
                    out["fields"][k] = v.strip()[:60]
                elif k == "budget" and isinstance(v, (int, float)) and 1 <= v <= 10000:
                    out["fields"][k] = float(v)
                elif k == "interest" and v in ("high", "medium", "low"):
                    out["fields"][k] = v
            allowed = set(INTENTS) | {"change", "question"}
            out["intents"] = list(dict.fromkeys(out["intents"] + [i for i in data.get("intents") or [] if i in allowed]))
            if data.get("language") in ("en", "ta"):
                out["language"] = data["language"]
            if "name" not in (data.get("fields") or {}) and expected == "name" and len(text.split()) <= 2 and data.get("fields"):
                out["fields"].pop("name", None)   # LLM read it as something else, not a name
            out["engine"] = "llm"
        except Exception as e:  # network, quota, bad JSON: the call must not die
            out["engine"] = f"rules (LLM failed: {type(e).__name__})"
    return out
