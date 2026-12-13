# Demo video script (about 4 minutes)

Before recording: `rm -f calls.db`, start the server, open Chrome or Edge, wear headphones, tick Voice and Consent. Screen-record with system audio + mic (Windows: OBS Studio).

| # | Scene | Say this as the customer | Point out |
|---|---|---|---|
| 1 | Success, English (phone 9000000001) | "Arun" / "2 BHK" / "OMR" / "60 lakhs" | Live customer record |
| 2 | Requirement change | "Actually make it 3 BHK" | Ledger shows `changed` |
| 3 | Contradiction | "My budget is 90 lakhs" then "the new one" | Agent asks before updating |
| 4 | Unrelated question | "Do you give home loan?" | Answers, then resumes |
| 5 | Language switch | "தமிழ்ல பேசுங்க", then "நாளைக்கு காலை" | Voice changes to Tamil, call closes |
| 6 | Memory (same phone, start again) | "yes" | "Welcome back Arun" |
| 7 | Interruption (tick barge-in) | Talk while the agent is speaking | Agent stops; turn marked `barge-in` |
| 8 | Failure: silence (phone 9000000002) | Stay quiet about 30 s | `no_response` |
| 9 | Failure: not interested (9000000003, outbound) | "I am not interested" | Call ends politely |
| 10 | Failure: opt out (9000000004) | "Don't call me again", then start outbound again | Call is blocked |
| 11 | Dashboard | Open a call | Duration, outcomes, failure reasons, audio, summary |
| 12 | Rules | Change a threshold and save | Configurable qualification |

Rehearse once: speech recognition can mishear. If it does, keep it in the video and show the recovery.
