"""Conversation engine. The LLM understands and phrases; this file DECIDES.
State is a plain dict so it can be stored in SQLite after every turn."""
import json, re
import llm
from understand import understand

SLOTS = ["name", "requirement", "location", "budget", "callback_time"]

T = {
 "greet_in": ("Hello, thank you for calling {biz}. I'm {agent}, an AI assistant.", "வணக்கம், {biz}-க்கு call பண்ணதுக்கு நன்றி. நான் {agent}, AI assistant."),
 "greet_out": ("Hello, I'm {agent}, an AI assistant calling from {biz} about your home enquiry.", "வணக்கம், நான் {agent}, {biz}-ல இருந்து பேசுற AI assistant. உங்க வீடு enquiry பத்தி call பண்றேன்."),
 "welcome_back": ("Welcome back{name}. Last time you told me: {facts}. Is that still correct?", "மறுபடியும் வணக்கம்{name}. போன தடவை சொன்னது: {facts}. இது இன்னும் சரியா?"),
 "name": ("May I know your name?", "உங்க பேர் என்னன்னு சொல்லுங்க?"),
 "requirement": ("What size of home are you looking for, such as 2 or 3 BHK?", "எத்தனை BHK வீடு தேடுறீங்க?"),
 "location": ("Which area do you prefer?", "எந்த area-ல வேணும்?"),
 "budget": ("What budget do you have in mind?", "உங்க budget எவ்வளவு?"),
 "callback_time": ("When should our advisor call you back?", "எங்க advisor எப்போ உங்களுக்கு call பண்ணட்டும்?"),
 "conflict": ("Just to check: earlier you said {old}, now I heard {new}. Which one should I keep?", "ஒரு சின்ன clarification: முன்னாடி {old} சொன்னீங்க, இப்போ {new} கேட்டுச்சு. எதை வெச்சுக்கட்டும்?"),
 "updated": ("Sure, I've changed it from {old} to {new}.", "சரிங்க, {old}-ஐ {new}-ஆ மாத்திட்டேன்."),
 "kept": ("Okay, I'll keep {old}.", "சரிங்க, {old} அப்படியே இருக்கட்டும்."),
 "offtopic": ("I don't have that information, but our advisor can help with it.", "அந்த தகவல் என்கிட்ட இல்ல, எங்க advisor உதவுவார்."),
 "unclear": ("Sorry, I didn't catch that.", "மன்னிக்கவும், சரியா புரியல."),
 "silence": ("Are you still there?", "Line-ல இருக்கீங்களா?"),
 "resume": ("As I was asking:", "நான் கேட்டது:"),
 "switched": ("Sure, let's continue in English.", "சரிங்க, தமிழ்ல பேசலாம்."),
 "close_qualified": ("Thank you{name}. I've noted {facts}. Our advisor will call you back (preferred time: {when}). Have a good day!", "நன்றி{name}. {facts} note பண்ணிட்டேன். எங்க advisor call பண்ணுவார் (நேரம்: {when}). நல்ல நாள்!"),
 "close_plain": ("Thank you for your time{name}. Have a good day!", "உங்க நேரத்துக்கு நன்றி{name}. நல்ல நாள்!"),
 "close_dnc": ("Understood. We will not call you again. Sorry for the trouble.", "சரிங்க. இனி call பண்ண மாட்டோம். தொந்தரவுக்கு மன்னிக்கவும்."),
 "close_wrong": ("Sorry, I've reached the wrong number. Have a good day.", "மன்னிக்கவும், தப்பான number. நல்ல நாள்."),
 "close_human": ("Sure. I'll have a human advisor call you with these details.", "சரிங்க. எங்க advisor நேரடியா உங்களுக்கு call பண்ணுவார்."),
 "close_busy": ("No problem. We'll call you back (preferred time: {when}). Bye!", "பரவாயில்ல. அப்புறம் call பண்றோம் (நேரம்: {when}). Bye!"),
 "close_silent": ("I can't hear you, so I'll end the call now. We'll try again later.", "உங்க குரல் கேக்கல, அதனால call-ஐ முடிக்கிறேன். அப்புறம் try பண்றோம்."),
 "close_unclear": ("I'm having trouble understanding. A human advisor will call you instead.", "எனக்கு சரியா புரிய சிரமமா இருக்கு. எங்க advisor நேரடியா call பண்ணுவார்."),
}


def say(key, lang, **kw):
    return T[key][1 if lang == "ta" else 0].format(**kw)


def show(field, value, lang="en"):
    if field == "budget":
        return f"₹{value / 100:g} crore" if value >= 100 else f"₹{value:g} lakh"
    return str(value)


def facts_line(facts, lang):
    order = ["requirement", "location", "budget"]
    return ", ".join(show(f, facts[f], lang) for f in order if f in facts) or ("உங்க விவரங்கள்" if lang == "ta" else "your details")


def new_state(direction="inbound", lang="en", memory=None):
    memory = memory or {}
    return {"direction": direction, "lang": lang, "facts": dict(memory), "ledger": [], "pending": None, "asked": None,
            "tries": {}, "silence": 0, "unclear": 0, "turn": 0, "ended": False, "outcome": None, "failure": None,
            "returning": any(k in memory for k in ("requirement", "location", "budget")), "engine": "rules", "interruptions": 0}


def start(state, cfg):
    biz = dict(biz=cfg["business"]["name"], agent=cfg["business"]["agent_name"])
    lang = state["lang"]
    hello = say("greet_out" if state["direction"] == "outbound" else "greet_in", lang, **biz)
    if state["returning"]:
        f = state["facts"]
        name = f" {f['name']}" if "name" in f else ""
        state["asked"] = "confirm_memory"
        return hello + " " + say("welcome_back", lang, name=name, facts=facts_line(f, lang))
    state["asked"] = next_slot(state, cfg)
    return hello + " " + say(state["asked"], lang)


def next_slot(state, cfg):
    for s in SLOTS:
        if s not in state["facts"] and state["tries"].get(s, 0) < cfg["limits"]["slot_retries"]:
            return s
    return None


def record(state, field, value, status, old=None):
    state["ledger"].append({"turn": state["turn"], "field": field, "value": value, "old": old, "status": status})


def qualify(facts, cfg):
    w, score, reasons = cfg["weights"], 0, []
    bhk = str(facts.get("requirement", "")).split(" ")[0]
    need, budget = cfg["min_budget_lakhs"].get(bhk), facts.get("budget")
    if need and budget:
        if budget >= need:
            score += w["budget_fit"]; reasons.append("budget fits")
        else:
            reasons.append(f"budget below ₹{need} lakh minimum for {bhk} BHK")
    else:
        reasons.append("budget or size unknown")
    if facts.get("location") in cfg["locations"]:
        score += w["location_served"]; reasons.append("area served")
    else:
        reasons.append("area not served or unknown")
    interest = facts.get("interest") or ("medium" if budget and bhk else "low")
    score += w["interest"][interest]; reasons.append(f"{interest} interest")
    if facts.get("callback_time"):
        score += w["callback_given"]; reasons.append("callback time given")
    grade = "hot" if score >= cfg["thresholds"]["hot"] else "warm" if score >= cfg["thresholds"]["warm"] else "cold"
    return {"score": score, "grade": grade, "interest": interest, "reasons": reasons}


def finish(state, outcome, key, failure=None, **kw):
    state.update(ended=True, outcome=outcome, failure=failure, asked=None, pending=None)
    name = f" {state['facts']['name']}" if "name" in state["facts"] else ""
    kw.setdefault("name", name)
    return say(key, state["lang"], **kw)


def close(state, cfg):
    f, lang = state["facts"], state["lang"]
    grade = qualify(f, cfg)["grade"]
    if "budget" in f and "requirement" in f:
        return finish(state, "qualified" if grade != "cold" else "unqualified", "close_qualified",
                      None if grade != "cold" else "did not meet qualification rules",
                      facts=facts_line(f, lang), when=f.get("callback_time") or ("விரைவில்" if lang == "ta" else "soon"))
    return finish(state, "incomplete", "close_plain", "required details not collected")


def phrase(draft, text, state, cfg):
    """Let the LLM make the decided reply sound natural. Numbers must survive."""
    if not llm.enabled() or state["ended"]:
        return draft
    try:
        system = (f"You are {cfg['business']['agent_name']}, a polite phone agent for {cfg['business']['name']}. Rewrite the DRAFT "
                  f"as natural spoken {'Tamil (everyday, English words allowed)' if state['lang'] == 'ta' else 'Indian English'}. "
                  "Keep every fact, number and question. Add no new facts, promises or prices. Max 2 short sentences. Reply with the line only.")
        out = llm.chat(system, f"Customer said: {text}\nDRAFT: {draft}")
        digits = lambda s: set(re.findall(r"\d+", s))
        return out if out and len(out) < 400 and digits(out) == digits(draft) else draft
    except Exception:
        return draft


def turn(state, text, cfg, event=None):
    """event: None | 'silence' | 'stt_error'. Returns the agent reply."""
    if state["ended"]:
        return ""
    state["turn"] += 1
    lang = state["lang"]
    asked = state["asked"]

    def reask():
        if state["pending"]:
            p = state["pending"]
            return say("conflict", state["lang"], old=show(p["field"], p["old"]), new=show(p["field"], p["new"]))
        if state["asked"] == "confirm_memory":
            return say("welcome_back", state["lang"], name="", facts=facts_line(state["facts"], state["lang"]))
        return say(state["asked"], state["lang"]) if state["asked"] else ""

    if event == "silence":
        state["silence"] += 1
        if state["silence"] > cfg["limits"]["silence_prompts"]:
            return finish(state, "no_response", "close_silent", "customer silent")
        return say("silence", lang) + " " + reask()

    text = (text or "").strip()
    u = understand(text, cfg, state["pending"]["field"] if state["pending"] else asked, lang, state["facts"]) if text else \
        {"intents": [], "fields": {}, "language": lang, "engine": state["engine"]}
    state["silence"], state["engine"] = 0, u["engine"]
    switched = u["language"] != lang
    lang = state["lang"] = u["language"]
    intents, fields = u["intents"], u["fields"]

    if "no" in intents and fields:          # "no, 3 BHK" / "illa 3 BHK" is a correction
        intents.append("change")

    # 1. Calls that must end now
    for intent, outcome, key in (("dnc", "do_not_call", "close_dnc"), ("wrong_number", "wrong_number", "close_wrong"),
                                 ("not_interested", "not_interested", "close_plain"), ("human", "transfer_to_human", "close_human")):
        if intent in intents:
            return finish(state, outcome, key, {"do_not_call": "customer opted out", "wrong_number": "wrong number",
                                                "not_interested": "customer not interested"}.get(outcome))
    if "busy" in intents:
        if "callback_time" in fields:
            record(state, "callback_time", fields["callback_time"], "set")
            state["facts"]["callback_time"] = fields["callback_time"]
        return finish(state, "callback_scheduled", "close_busy",
                      when=state["facts"].get("callback_time") or ("அப்புறம்" if lang == "ta" else "later"))

    parts = []
    handled = False

    # 2. Answer to an open contradiction
    if state["pending"]:
        p = state["pending"]
        f, chosen = p["field"], None
        if f in fields:
            chosen = fields.pop(f)
        elif re.search(r"\b(new|latest|second|puthusu)\b|புதுசு|புதிய", text.lower()):
            chosen = p["new"]
        elif re.search(r"\b(old|first|earlier|previous|pazhaya)\b|பழைய|முன்னாடி", text.lower()):
            chosen = p["old"]
        elif "yes" in intents:
            chosen = p["new"]
        elif "no" in intents:
            chosen = p["old"]
        if chosen is not None:
            handled = True
            state["pending"] = None
            if chosen == p["old"]:
                record(state, f, p["new"], "rejected", p["old"]); parts.append(say("kept", lang, old=show(f, chosen)))
            else:
                state["facts"][f] = chosen; record(state, f, chosen, "confirmed_change", p["old"])
                parts.append(say("updated", lang, old=show(f, p["old"]), new=show(f, chosen)))

    elif asked == "confirm_memory" and ("yes" in intents or "no" in intents or fields):
        handled = True
        if "no" in intents and not fields:
            for f in ("requirement", "location", "budget"):
                if f in state["facts"]:
                    record(state, f, None, "withdrawn", state["facts"].pop(f))
        asked = state["asked"] = None
        intents.append("change")

    # 3. New facts: set, explicit change, or contradiction
    for f, v in fields.items():
        old = state["facts"].get(f)
        handled = True
        if old is None:
            state["facts"][f] = v; record(state, f, v, "set")
        elif str(old).lower() != str(v).lower():
            if "change" in intents or f in ("interest", "callback_time") or asked == f:
                state["facts"][f] = v; record(state, f, v, "changed", old)
                if f != "interest":
                    parts.append(say("updated", lang, old=show(f, old), new=show(f, v)))
            elif not state["pending"]:
                state["pending"] = {"field": f, "old": old, "new": v}
                record(state, f, v, "needs_clarification", old)

    # 4. Side questions: answer, then return to where we were
    if "question" in intents:
        hit = next((q for q in cfg["faq"] if any(k in text.lower() for k in q["keys"])), None)
        if hit:
            parts.append(hit["ta" if lang == "ta" else "en"]); handled = True
        elif not fields:
            parts.append(say("offtopic", lang)); handled = True
    if switched:
        parts.insert(0, say("switched", lang)); handled = True
    if "yes" in intents or "no" in intents:
        handled = True

    if "bye" in intents:
        return close(state, cfg)

    # 5. Retry logic
    if not handled:
        state["unclear"] += 1
        if state["unclear"] >= cfg["limits"]["unclear_retries"]:
            return finish(state, "failed", "close_unclear", "speech recognition failed" if event == "stt_error" else "could not understand customer")
        parts.append(say("unclear", lang))
    else:
        state["unclear"] = 0

    # 6. Next action
    if state["pending"]:
        parts.append(reask())
    else:
        previous = asked if asked in SLOTS else None
        if previous and previous not in state["facts"]:
            state["tries"][previous] = state["tries"].get(previous, 0) + 1
        nxt = next_slot(state, cfg)
        state["asked"] = nxt
        if not nxt:
            return " ".join(parts + [close(state, cfg)])
        if nxt == previous and "question" in intents:
            parts.append(say("resume", lang))
        parts.append(say(nxt, lang))
    return phrase(" ".join(parts), text, state, cfg)


def summary(state, cfg):
    f, q = state["facts"], qualify(state["facts"], cfg)
    changes = [f"{e['field']}: {show(e['field'], e['old'])} -> {show(e['field'], e['value'])} (turn {e['turn']})" for e in state["ledger"]
               if e["status"] in ("changed", "confirmed_change")]
    return (f"{state['direction'].title()} call. {f.get('name', 'Unknown caller')} wants {f.get('requirement', 'unspecified size')} "
            f"in {f.get('location', 'unspecified area')}, budget {show('budget', f['budget']) if 'budget' in f else 'not given'}. "
            f"Lead {q['grade']} ({q['score']}/100). Outcome: {state['outcome'] or 'in progress'}."
            + (" Changes: " + "; ".join(changes) + "." if changes else ""))
