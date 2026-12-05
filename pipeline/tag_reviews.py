"""Turn a local Trustpilot scrape (JSON lines, not committed) into the de-identified review table
used by the dashboard: no reviewer names, no review text, only dates, rating, country, language,
reply timing and keyword-based topic flags.

Run:  python pipeline/tag_reviews.py path/to/tp_reviews.jsonl
Source: https://www.trustpilot.com/review/www.fptrading.com (public pages a signed-out visitor can see)
"""
import csv, hashlib, json, re, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/raw/trustpilot_reviews_sample.csv"

# Topic dictionary: English plus the main other review languages (Italian, Polish, Spanish, French, German)
TOPICS = {
    "support_staff": r"support|assist|help|service|manager|agent|team|respon|explain|patient|"
                     r"assistenza|supporto|servizio|aiut|gentil|obsług|pomoc|consultant|atenci|ayuda|equipe|hilfe",
    "funding_withdrawal": r"withdraw|deposit|payout|fund|money|prelievo|preliev|deposit|wypła|wpła|retiro|dep[oó]sito|retrait|auszahl",
    "execution_pricing": r"spread|execution|slippage|swap|commission|fee|leverage|pricing|price|costi|commissioni|spread|prowiz|comisi",
    "platform_app": r"platform|app\b|mt4|mt5|metatrader|ctrader|tradingview|piattaforma|platforma|plataforma|plateforme",
    "onboarding_kyc": r"account|verif|kyc|document|register|registr|sign up|open(ed|ing)? an|conto|konto|cuenta|compte",
    "education": r"learn|educat|webinar|course|beginner|imparare|nauk|aprend|formation",
}
NEG_WORDS = r"scam|fraud|never|not able|cannot|can't|blocked|refus|lost|truffa|oszust|estafa|arnaque|betrug"


def main(src):
    rows = []
    for line in open(src):
        r = json.loads(line)
        text = f"{r.get('title') or ''} {r.get('text') or ''}".lower()
        pub = datetime.fromisoformat(r["published"].replace("Z", "+00:00"))
        rep = r.get("reply_published")
        rep_dt = datetime.fromisoformat(rep.replace("Z", "+00:00")) if rep else None
        row = {
            "review_key": hashlib.sha1(r["id"].encode()).hexdigest()[:12],
            "published_utc": pub.strftime("%Y-%m-%d %H:%M:%S"),
            "rating": r["rating"],
            "country": r.get("country") or "",
            "language": r.get("language") or "",
            "invited": int("invit" in (r.get("verification") or "").lower() or "invitation" in (r.get("source") or "").lower()),
            "first_review": int((r.get("consumer_reviews") or 0) <= 1),
            "has_reply": int(rep_dt is not None),
            "reply_hours": round((rep_dt - pub).total_seconds() / 3600, 2) if rep_dt else "",
            "text_chars": len(r.get("text") or ""),
            "complaint_language": int(bool(re.search(NEG_WORDS, text))),
        }
        for t, pat in TOPICS.items():
            row[f"topic_{t}"] = int(bool(re.search(pat, text)))
        rows.append(row)
    rows.sort(key=lambda x: x["published_utc"])
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} reviews -> {OUT.relative_to(ROOT)} ({rows[0]['published_utc'][:10]} to {rows[-1]['published_utc'][:10]})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tp_reviews.jsonl")
