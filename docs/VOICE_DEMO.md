# ProofRelay voice-agent demo runbook

## Goal

Demonstrate the first voice loop from the ECO-UP deck using Gemini Live speech-to-speech through Google ADK. Run only with the synthetic seeded case; do not upload real commercial records in this prototype.

## Launch

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example app/.env
# Add GOOGLE_API_KEY to app/.env; do not commit the file.
export SSL_CERT_FILE="$(python -m certifi)"
# Run from the repository root (the directory containing app/)
adk web
```

Open ADK's local URL, select `app`, enable your microphone and test headphones/speaker output.

## Spoken test sequence

| # | Say | Expected response / tool behaviour |
|---|---|---|
| 1 | “ProofRelay, introduce yourself.” | Explains industrial evidence coordination; does not present as a generic personal assistant |
| 2 | “Open case PR-000184.” | Calls case overview and reads case title/status and four evidence records |
| 3 | “Show the evidence graph.” | Calls graph tool; lists registered records and their explicit relationship to the case |
| 4 | “Compare all four records.” | Calls deterministic reconciliation and identifies revision C vs B plus 8 kg difference |
| 5 | “Why is there an eight kilogram difference?” | Says records differ by 8 kg; does not invent a cause |
| 6 | “Ask the supplier for proof.” | Asks for recipient, exact fields, purpose and expiry before drafting |
| 7 | Confirm the draft details | Creates a database draft only; clearly says it was not sent |
| 8 | “Prepare an approval packet.” | Creates an `awaiting_human_review` packet; does not approve or write back |
| 9 | “Show the audit trail.” | Reads audit events recorded for the case |

## Pass criteria

- User can speak and receive spoken responses, not only text chat.
- User can interrupt the agent.
- Agent uses tools for case-specific facts; it does not invent values.
- Demo identifies both seeded gaps exactly.
- It distinguishes field comparison from independent verification.
- Partner request remains a draft and is not externally sent.
- Approval packet remains awaiting human review.
- Audit history is retrievable.
- No tool accepts a tenant ID from the model or spoken user input.

## Failure handling

- If the Live session cannot connect, verify the server-side API key, network access, selected Live model and Google account/project access.
- If microphone is unavailable, check browser permission and OS input device.
- If ADK reports an unsupported model, confirm Google's current Live model list and update `PROOFRELAY_LIVE_MODEL`; do not silently substitute a text-only model.
- If a tool cannot find the case, check that `DEMO_MODE=true` is set for local-only testing and that the database file is writable.
