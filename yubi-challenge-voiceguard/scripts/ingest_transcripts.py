"""Convert a public transcript corpus (CSV or JSONL) into voiceguard JSONL.

Usage:
  python scripts/ingest_transcripts.py in.csv out.jsonl --text-col conversation [--limit 5000]

Expects one conversation per row, in a text column with lines like 'Agent: ...' / 'Customer: ...'.
Real corpora have no timestamps, borrower ids or timezones, so those are synthesised
deterministically (daytime, IST, one borrower per row). Use it to measure FALSE-ALARM behaviour on
human-written customer-service language, not recall: public corpora contain no labelled
collections-policy violations. The schema of any specific Hugging Face/Kaggle dataset must be
checked by you; this script does not assume one beyond the 'Speaker: text' convention.
"""
import csv
import json
import re
import sys

BASE_TS = 1_767_261_600
LINE = re.compile(r"^\s*(agent|customer|caller|user|client|borrower|assistant)\s*[:\-]\s*(.*)$", re.I)
AGENT = {"agent", "assistant"}


def parse(text):
    turns = []
    for ln in str(text).splitlines():
        m = LINE.match(ln)
        if m:
            turns.append({"speaker": "agent" if m.group(1).lower() in AGENT else "borrower", "text": m.group(2)})
        elif turns and ln.strip():
            turns[-1]["text"] += " " + ln.strip()
    return turns


def rows(path, text_col):
    if path.endswith(".jsonl"):
        for ln in open(path, encoding="utf-8"):
            yield json.loads(ln)[text_col]
    else:
        csv.field_size_limit(sys.maxsize)
        for r in csv.DictReader(open(path, encoding="utf-8", newline="")):
            yield r[text_col]


def main(argv):
    src, dst = argv[1], argv[2]
    col = argv[argv.index("--text-col") + 1] if "--text-col" in argv else "conversation"
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 10**9
    n = 0
    with open(dst, "w", encoding="utf-8") as f:
        for i, txt in enumerate(rows(src, col)):
            if i >= limit:
                break
            turns = parse(txt)
            if not turns:
                continue
            for k, t in enumerate(turns):
                t["t"] = k * 6.0
            f.write(json.dumps({"call_id": f"real-{i:08d}", "borrower_id": f"rb-{i:08d}", "start_ts": BASE_TS + i,
                                "tz_offset_min": 330, "turns": turns}) + "\n")
            n += 1
    print(f"wrote {n} calls -> {dst}")


if __name__ == "__main__":
    main(sys.argv)
