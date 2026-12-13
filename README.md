# Nest Homes AI Voice Agent

Voice agent for real-estate lead qualification in English and Tamil. "Nest Homes" is a fictional demo business.

## Run
1. Python 3.9+. No packages to install.
2. LLM key: copy `.env.example` to `.env` and put your key in `LLM_API_KEY` (a Gemini key from Google AI Studio; any OpenAI-compatible API also works by changing the base URL and model).
3. `python3 server.py`, then open http://localhost:8000 in Chrome or Edge.
4. `python3 test_scenarios.py` runs the 20 conversation tests.

Without a key it runs in rules-only mode; each agent message is labelled `llm` or `rules`.

## Unique feature
**Change ledger**: every fact has a history (set, changed, needs clarification, confirmed, rejected), visible live during the call.

## Documents
`docs/ARCHITECTURE.md`, `docs/TEST_SCENARIOS.md`, `docs/DEMO_SCRIPT.md`

## Limitations
- Calls are simulated in the browser; no real phone line. A telephony provider (Twilio, Exotel) would call the same APIs.
- Browser speech recognition listens in one language at a time and needs internet. Switch by saying "speak in Tamil" / "speak in English" or using the menu.
- Voice barge-in needs headphones; the Interrupt button works without.
- Recordings hold the microphone side only, and only with consent.
- Single-user demo: no login; the server listens on localhost only.
