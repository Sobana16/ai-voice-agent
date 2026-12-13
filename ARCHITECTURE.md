# Conversation flow architecture

![flow](architecture.png)

## Design principle: the LLM understands, the code decides
| Layer | File | Job |
|---|---|---|
| Voice | `static/index.html` | Browser STT/TTS (`en-IN`, `ta-IN`), barge-in, silence timer, recording |
| Understanding | `understand.py` | LLM + rules: utterance -> intents, fields, language |
| Decision | `engine.py` | Fact ledger, contradiction check, retries, next action, qualification |
| Phrasing | `engine.phrase` | LLM rewrites the decided reply; rejected if any number changes |
| API + storage | `server.py` | REST APIs, SQLite (`customers`, `calls`, `messages`) |

If the LLM is missing, slow or wrong, the call continues on rules and templates.

## Change / contradiction handling
| Situation | Behaviour |
|---|---|
| New value with correction words ("actually", "no, ...", "illa ...") | Update, say what changed, log `changed` |
| Different value without them | Keep old, ask which is right, log `needs_clarification` |
| Customer chooses | Log `confirmed_change` or `rejected` |
| Unrelated question | Answer from FAQ (or say it is unknown), repeat the pending question |

## Failure handling
| Event | Action | Stored outcome |
|---|---|---|
| Silence (8 s) | Prompt twice, then end | `no_response` |
| Speech error / not understood | Retry, end after 3 | `failed` + reason |
| Same question unanswered twice | Skip it, move on | `incomplete` if key facts missing |
| Hang up | Save partial record | `dropped` |
| Opt out | End, block future outbound calls | `do_not_call` |

## APIs
`POST` and `PUT` need header `X-App: voice-agent`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/calls` | Start `{phone, direction, lang}` |
| POST | `/api/calls/{id}/turn` | `{text}` or `{event: silence / stt_error}` |
| POST | `/api/calls/{id}/end` | Hang up |
| POST / GET | `/api/calls/{id}/audio` | Recording |
| GET | `/api/calls/{id}` | Transcript, record, ledger, summary |
| GET | `/api/stats` | Dashboard data |
| GET / PUT | `/api/rules` | Qualification rules |
