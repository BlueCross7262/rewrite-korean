# -*- coding: utf-8 -*-
from __future__ import annotations
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
ROOT = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
import guides_local as gl  # noqa: E402

BASE = SKILL / "references" / "base-guidelines.json"
REG = ROOT / "skills" / "styleguide-builder" / "scripts" / "register_guide.py"


def _run(*args, cwd):
    return subprocess.run([sys.executable, "-X", "utf8", *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", cwd=cwd)


class MergeTest(unittest.TestCase):
    def test_merge_adds_name_and_tables_without_touching_base(self):
        base = {"장피엠": ["a.md"], "_builtin": ["장피엠"], "_checks": {"장피엠": {"md": "x"}}}
        local = {"내글": ["/abs/k/내글.md"], "_checks": {"내글": {"md": "y"}}, "_genre_of": {"내글": "줄글"}}
        out = gl.merge(base, local)
        self.assertEqual(out["내글"], ["/abs/k/내글.md"])
        self.assertEqual(out["_checks"], {"장피엠": {"md": "x"}, "내글": {"md": "y"}})
        self.assertEqual(out["_genre_of"], {"내글": "줄글"})
        self.assertEqual(out["_builtin"], ["장피엠"])
        self.assertNotIn("내글", base)
        self.assertEqual(base["_checks"], {"장피엠": {"md": "x"}})

    def test_load_merged_without_local_file_equals_base(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(gl.load_merged(BASE, Path(d)), json.loads(BASE.read_text(encoding="utf-8")))

    def test_local_path_is_under_project(self):
        self.assertEqual(gl.local_path(Path("/p")), Path("/p") / "styleguides" / "guides.local.json")


class RegisterOverlayTest(unittest.TestCase):
    def test_register_writes_overlay_and_leaves_base_alone(self):
        before = BASE.read_bytes()
        with tempfile.TemporaryDirectory() as d:
            proj = Path(d)
            kit = proj / "styleguides" / "jangpm"
            kit.parent.mkdir(parents=True)
            src = ROOT / "styleguides" / "jangpm"
            shutil.copytree(src, kit, ignore=shutil.ignore_patterns("corpus"))
            r = _run(REG, "--kit", "styleguides/jangpm", "--name", "내가이드", cwd=proj)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            local = json.loads(gl.local_path(proj).read_text(encoding="utf-8"))
            self.assertIn("내가이드", local)
            self.assertTrue(Path(local["내가이드"][0]).is_absolute(), local["내가이드"])
            self.assertIn(kit.resolve().as_posix(), local["_checks"]["내가이드"]["md"])
            merged = gl.load_merged(BASE, proj)
            self.assertIn("내가이드", merged)
            self.assertEqual(merged["_checker_kind"]["내가이드"], "style")
            r2 = _run(REG, "--kit", "styleguides/jangpm", "--name", "내가이드", cwd=proj)
            self.assertIn("[skip]", r2.stdout)
            r3 = _run(REG, "--remove", "내가이드", cwd=proj)
            self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
            self.assertNotIn("내가이드", json.loads(gl.local_path(proj).read_text(encoding="utf-8")))
            r4 = _run(REG, "--remove", "개조식", cwd=proj)
            self.assertEqual(r4.returncode, 1)
        self.assertEqual(BASE.read_bytes(), before, "기본 가이드 파일이 바뀌었다")


if __name__ == "__main__":
    unittest.main()
