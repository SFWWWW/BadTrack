"""End-to-end tests for CLI subcommands, session storage round-trip, and 300 DPI figure generation."""

from __future__ import annotations

import json
from pathlib import Path

from badtrack.cli import main
from badtrack.simulator import simulate_session
from badtrack.storage import load_session, save_session


def test_storage_roundtrip(tmp_path: Path):
    s = simulate_session("novice_01", "novice", "doubles", num_hits=10, seed=5)
    saved = save_session(s, tmp_path / "test_session.session.json")
    loaded = load_session(saved)
    assert loaded.session_id == s.session_id
    assert loaded.discipline == "doubles"
    assert len(loaded.hits) == len(s.hits)
    assert len(loaded.samples) == len(s.samples)
    assert loaded.samples[0].aoi == s.samples[0].aoi


def test_cli_end_to_end_simulate_analyze_calibrate_protocol(tmp_path: Path):
    out_sim = tmp_path / "sim_study"
    rc = main(["simulate", "--out", str(out_sim), "--captains", "2", "--novices", "4", "--hits", "20", "--seed", "7"])
    assert rc == 0

    summary = json.loads((out_sim / "study_summary.json").read_text(encoding="utf-8"))
    assert summary["session_count"] == 12
    assert (out_sim / "metrics_table.csv").exists()
    assert len(summary["figures"]) == 5
    for fig in summary["figures"]:
        p = Path(fig)
        assert p.exists() and p.stat().st_size > 10_000
    assert len(list((out_sim / "coaching_reports").glob("*_report.md"))) == 4

    # Re-run `analyze` on the persisted sessions directory
    out_an = tmp_path / "reanalyzed"
    assert main(["analyze", "--sessions", str(out_sim / "sessions"), "--out", str(out_an)]) == 0
    assert (out_an / "study_summary.json").exists()

    assert main(["calibrate-demo"]) == 0
    assert main(["protocol-check"]) == 0
