from __future__ import annotations
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
GUARD = ROOT / "hooks" / "model_guard.py"

WRITER = ("브리프는 C:/x/plugins/rewrite-korean/skills/slop-rewrite/references/writer.md 다. "
          "python -X utf8 \"C:/x/skills/slop-rewrite/scripts/check_all.py\" --guide 없음 --prompt --record r.md a.md 을 돌린다.")
REVIEW = "check_all.py --guide 장피엠 --bundle a.md 을 돌려 references/subagent.md 대로 한다."
PLAIN = "이 저장소에서 Foo 클래스를 찾아 줘."


def _transcript(dirpath, models):
    p = Path(dirpath) / "t.jsonl"
    lines = [json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}})]
    for m in models:
        lines.append(json.dumps({"type": "assistant", "message": {"model": m, "content": []}}))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


def _run(payload, env_extra=None):
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE",
                        "CLAUDE_PLUGIN_OPTION_ALLOWEDMODELS")}
    env.update(env_extra or {})
    r = subprocess.run([sys.executable, "-X", "utf8", str(GUARD)], input=json.dumps(payload),
                       capture_output=True, text=True, encoding="utf-8", env=env)
    return r


def _payload(prompt, model=None, tool="Agent", transcript="", agent_id=None):
    ti = {"description": "d", "subagent_type": "general-purpose"}
    if prompt is not None:
        ti["prompt"] = prompt
    if model is not None:
        ti["model"] = model
    p = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": ti,
         "transcript_path": transcript, "session_id": "s"}
    if agent_id:
        p["agent_id"] = agent_id
    return p


class GuardTest(unittest.TestCase):
    def assertAllow(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def assertDeny(self, r, needle=None):
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("model", out["permissionDecisionReason"])
        if needle:
            self.assertIn(needle, out["permissionDecisionReason"])

    def test_01_plain_haiku_allowed(self):
        self.assertAllow(_run(_payload(PLAIN, "haiku")))

    def test_02_sonnet_allowed(self):
        self.assertAllow(_run(_payload(WRITER, "sonnet")))

    def test_03_opus_allowed(self):
        self.assertAllow(_run(_payload(WRITER, "opus")))

    def test_04_haiku_denied(self):
        self.assertDeny(_run(_payload(WRITER, "haiku")), "haiku")

    def test_05_fable_denied(self):
        self.assertDeny(_run(_payload(WRITER, "fable")), "fable")

    def test_06_inherit_haiku_denied(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertDeny(_run(_payload(WRITER, transcript=_transcript(d, ["claude-opus-5-5", "claude-haiku-5-5"]))))

    def test_07_inherit_sonnet_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertAllow(_run(_payload(WRITER, transcript=_transcript(d, ["claude-sonnet-5-5"]))))

    def test_08_inherit_missing_transcript_denied(self):
        self.assertDeny(_run(_payload(WRITER, transcript="C:/no/such/t.jsonl")))

    def test_09_env_subagent_model_wins_over_main(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run(_payload(WRITER, transcript=_transcript(d, ["claude-opus-5-5"])),
                     {"CLAUDE_CODE_SUBAGENT_MODEL": "haiku"})
            self.assertDeny(r, "haiku")

    def test_10_force_env_overrides_param(self):
        r = _run(_payload(WRITER, "sonnet"),
                 {"CLAUDE_CODE_SUBAGENT_MODEL": "haiku", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"})
        self.assertDeny(r, "haiku")

    def test_11_other_tool_allowed(self):
        self.assertAllow(_run(_payload(WRITER, "haiku", tool="Bash")))

    def test_12_synthetic_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertAllow(_run(_payload(WRITER, transcript=_transcript(d, ["claude-sonnet-5-5", "<synthetic>"]))))

    def test_13_option_allows_haiku(self):
        self.assertAllow(_run(_payload(WRITER, "haiku"), {"CLAUDE_PLUGIN_OPTION_ALLOWEDMODELS": "haiku"}))

    def test_14_option_excludes_opus(self):
        self.assertDeny(_run(_payload(WRITER, "opus"), {"CLAUDE_PLUGIN_OPTION_ALLOWEDMODELS": "sonnet"}), "opus")

    def test_15_nested_without_model_denied(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run(_payload(WRITER, transcript=_transcript(d, ["claude-opus-5-5"]), agent_id="a1"))
            self.assertDeny(r)

    def test_16_review_mode_relative_denied(self):
        self.assertDeny(_run(_payload(REVIEW, "haiku")), "haiku")

    def test_17_missing_prompt_allowed(self):
        self.assertAllow(_run(_payload(None, "haiku")))

    def test_18_empty_option_uses_default(self):
        self.assertDeny(_run(_payload(WRITER, "haiku"), {"CLAUDE_PLUGIN_OPTION_ALLOWEDMODELS": " , "}), "haiku")

    def test_20_large_transcript_reads_across_chunks(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(_transcript(d, ["claude-haiku-5-5"]))
            pad = json.dumps({"type": "user", "message": {"role": "user", "content": "x" * 5000}})
            with p.open("a", encoding="utf-8") as f:
                f.write((pad + "\n") * 120)
            self.assertGreater(p.stat().st_size, 262144 * 2)
            self.assertDeny(_run(_payload(WRITER, transcript=str(p))), "haiku")

    def test_19_bad_stdin_allowed(self):
        r = subprocess.run([sys.executable, "-X", "utf8", str(GUARD)], input="not json",
                           capture_output=True, text=True, encoding="utf-8")
        self.assertAllow(r)


if __name__ == "__main__":
    unittest.main()
