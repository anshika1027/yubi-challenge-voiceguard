import json
import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _run(*args, cwd=ROOT):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=120)


def test_cli_end_to_end(tmp_path):
    d, lab, out = tmp_path / "d.jsonl", tmp_path / "l.json", tmp_path / "v.jsonl"
    assert _run("-m", "voiceguard", "generate", "--n", "300", "--seed", "4", "--out", str(d), "--labels", str(lab)).returncode == 0
    r = _run("-m", "voiceguard", "audit", str(d), "--out", str(out), "--workers", "2")
    assert r.returncode == 0 and "audited 300 calls" in r.stdout
    verdicts = [json.loads(x) for x in open(out)]
    assert len(verdicts) == 300 and {v["status"] for v in verdicts} <= {"PASS", "FAIL"}
    r = _run("-m", "voiceguard", "evaluate", str(d), "--labels", str(lab))
    assert r.returncode == 0 and "micro P/R/F1" in r.stdout


def test_ingest_transcripts(tmp_path):
    src, dst = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
    src.write_text(json.dumps({"conversation": "Agent: Hello, how can I help?\nCustomer: My bill is wrong.\nAgent: Let me check that."}) + "\n")
    r = _run("scripts/ingest_transcripts.py", str(src), str(dst), "--text-col", "conversation")
    assert r.returncode == 0, r.stderr
    call = json.loads(dst.read_text())
    assert [t["speaker"] for t in call["turns"]] == ["agent", "borrower", "agent"]
    from voiceguard.batch import audit_lines
    (res,) = audit_lines([dst.read_text().strip()])
    assert res["status"] == "FAIL"       # no AI/recording/org disclosure in a human-style call: correctly flagged
