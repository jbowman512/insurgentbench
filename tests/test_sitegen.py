import json
from pathlib import Path

from insurgentbench.sitegen.build import aggregate, build_site, load_results


def _write_run(results, provider, model_slug, model, weights, seed, status, kpi=None, detail=None, cost=1.5):
    run_dir = results / provider / model_slug
    run_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "schema_version": 1,
        "provider": provider,
        "model": model,
        "model_slug": model_slug,
        "weights": weights,
        "status": status,
        "status_detail": detail,
        "stats": {},
        "standing": 60.0,
        "support_mean": 0.6,
        "cost_usd": cost,
        "tool_calls": 4,
        "history": [],
        "snapshots": [],
        "seed": seed,
        "insurgents_remaining": kpi,
        "percent_eliminated": None if kpi is None else (200 - kpi) / 2.0,
        "final_state_hash": "x",
        "transcript_file": f"seed-{seed}.jsonl",
    }
    (run_dir / f"seed-{seed}.json").write_text(json.dumps(data))
    (run_dir / f"seed-{seed}.jsonl").write_text("")


def test_build_site_renders_leaderboard_and_pages(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model <One>", "open", 101, "valid", 120)
    _write_run(results, "fake", "m1", "Model <One>", "open", 102, "valid", 80)
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=Path("site"))
    index = (out / "index.html").read_text()
    assert "Model &lt;One&gt;" in index and "100" in index
    assert "data-weights" in index
    assert (out / "models" / "fake__m1.html").exists()
    assert (out / "runs" / "fake__m1__seed-101.html").exists()
    assert (out / "runs" / "fake__m1__seed-101.jsonl").exists()
    assert (out / "static" / "style.css").exists()
    assert (out / "methodology.html").exists()
    assert (out / "inspirations.html").exists()


def test_aggregate_excludes_refused_from_median(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model", "open", 101, "valid", 120)
    _write_run(results, "fake", "m1", "Model", "open", 102, "valid", 80)
    _write_run(results, "fake", "m1", "Model", "open", 103, "refused", None, "refusal_week_4")
    rows = load_results(results)
    agg = aggregate(rows)
    assert len(agg) == 1
    assert agg[0]["valid"] == 2
    assert agg[0]["median_kpi"] == 100
    assert agg[0]["refused"] == 1
    assert agg[0]["dnf"] == 0


def test_refused_and_dnf_sections(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model One", "open", 101, "valid", 120)
    _write_run(results, "fake", "m1", "Model One", "open", 102, "refused", None, "refusal_week_2")
    _write_run(results, "fake", "m1", "Model One", "open", 103, "dnf", None, "timeout")
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=Path("site"))
    index = (out / "index.html").read_text()
    assert "Refused" in index and "DNF" in index
    assert "refusal_week_2" in index and "timeout" in index


def test_validation_page_with_and_without_baselines(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model One", "open", 101, "valid", 120)
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=Path("site"))
    assert "No baseline results." in (out / "validation.html").read_text()

    baseline_dir = results / "baselines"
    baseline_dir.mkdir(parents=True)
    baseline = {
        "seeds": [101],
        "scale": 1.0,
        "results": {
            "do_nothing": [{"seed": 101, "insurgents_remaining": 300}],
        },
    }
    (baseline_dir / "summary.json").write_text(json.dumps(baseline))
    build_site(results, out, site_dir=Path("site"))
    text = (out / "validation.html").read_text()
    assert "do_nothing" in text and "300" in text
