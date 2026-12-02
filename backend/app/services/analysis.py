"""Post-conversation analysis: sentiment, resolution heuristic and a summary."""
import re

POSITIVE = {"thanks", "thank", "great", "perfect", "awesome", "love", "good", "helpful", "excellent", "resolved", "works"}
NEGATIVE = {"angry", "terrible", "bad", "awful", "useless", "hate", "broken", "frustrated", "worst", "cancel", "refund"}
RESOLVED_HINTS = ("thank", "that works", "that helps", "solved", "perfect", "great, thanks")


def analyze(messages: list[dict]) -> dict:
    user_text = " ".join(m["text"] for m in messages if m["role"] == "user").lower()
    words = re.findall(r"[a-z']+", user_text)
    pos = sum(w in POSITIVE for w in words)
    neg = sum(w in NEGATIVE for w in words)
    sentiment = "positive" if pos > neg else "negative" if neg > pos else "neutral"
    last_user = next((m["text"].lower() for m in reversed(messages) if m["role"] == "user"), "")
    resolved = any(h in last_user for h in RESOLVED_HINTS) if messages else None
    first_user = next((m["text"] for m in messages if m["role"] == "user"), "")
    turns = sum(m["role"] == "user" for m in messages)
    summary = (f"{turns} user turn(s). Opened with: “{first_user[:140]}”." if first_user else "No user speech.")
    return {"sentiment": sentiment, "resolved": resolved, "summary": summary}


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * pct / 100
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)
