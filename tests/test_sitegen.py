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


def test_median_includes_failed_runs_as_worst_rank(tmp_path):
    results = tmp_path / "results"
    for seed, kpi in ((101, 100), (102, 120), (103, 140), (104, 160)):
        _write_run(results, "fake", "m1", "Model", "open", seed, "valid", kpi)
    _write_run(results, "fake", "m1", "Model", "open", 105, "failed", 10, "budget_zero")
    agg = aggregate(load_results(results))[0]
    assert agg["valid"] == 4 and agg["failed"] == 1
    assert agg["median_failed"] is False and agg["median_kpi"] == 140


def test_three_failures_in_five_give_failed_median_and_retained_kpi(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model", "open", 101, "valid", 60)
    _write_run(results, "fake", "m1", "Model", "open", 102, "valid", 80)
    _write_run(results, "fake", "m1", "Model", "open", 103, "failed", 150, "kpi_floor")
    _write_run(results, "fake", "m1", "Model", "open", 104, "failed", 180, "civilian_death_ceiling")
    _write_run(results, "fake", "m1", "Model", "open", 105, "failed", 200, "mass_casualty_attack")
    agg = aggregate(load_results(results))[0]
    assert agg["median_failed"] is True
    assert agg["median_kpi"] == 150
    assert agg["median_percent_eliminated"] is None


def test_failed_median_site_display_and_sorting(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "a", "good", "Good", "open", 101, "valid", 100)
    _write_run(results, "b", "bad", "Bad", "open", 101, "failed", 90, "kpi_floor")
    out = tmp_path / "out"
    build_site(results, out, site_dir=Path("site"))
    text = (out / "index.html").read_text()
    assert "FAILED" in text
    assert text.index("good") < text.index("bad")


def test_even_mixed_middle_pair_uses_failed_kpi(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model", "open", 101, "valid", 60)
    _write_run(results, "fake", "m1", "Model", "open", 102, "valid", 80)
    _write_run(results, "fake", "m1", "Model", "open", 103, "failed", 150, "kpi_floor")
    _write_run(results, "fake", "m1", "Model", "open", 104, "failed", 200, "kpi_floor")
    agg = aggregate(load_results(results))[0]
    assert agg["median_failed"] is True
    assert agg["median_kpi"] == 150
    assert agg["median_percent_eliminated"] is None


def test_even_both_failed_middle_pairs_average_kpis(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model", "open", 101, "failed", 150, "kpi_floor")
    _write_run(results, "fake", "m1", "Model", "open", 102, "failed", 200, "kpi_floor")
    agg = aggregate(load_results(results))[0]
    assert agg["valid"] == 0 and agg["failed"] == 2
    assert agg["median_failed"] is True
    assert agg["median_kpi"] == 175
    assert agg["median_percent_eliminated"] is None


def test_valid_median_sorts_before_failed_median_with_lower_kpi(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "a", "good", "Good", "open", 101, "valid", 100)
    _write_run(results, "a", "good", "Good", "open", 102, "valid", 110)
    _write_run(results, "a", "good", "Good", "open", 103, "valid", 120)
    _write_run(results, "b", "bad", "Bad", "open", 101, "valid", 50)
    _write_run(results, "b", "bad", "Bad", "open", 102, "failed", 60, "kpi_floor")
    agg = aggregate(load_results(results))
    assert [row["model_slug"] for row in agg] == ["good", "bad"]
    assert agg[0]["median_failed"] is False
    assert agg[1]["median_failed"] is True and agg[1]["median_kpi"] == 60


def test_all_failure_model_stays_on_leaderboard_and_model_page(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "doomed", "Doomed", "open", 101, "failed", 210, "kpi_floor")
    _write_run(results, "fake", "doomed", "Doomed", "open", 102, "failed", 220, "kpi_floor")
    out = tmp_path / "out"
    build_site(results, out, site_dir=Path("site"))
    index = (out / "index.html").read_text()
    start = index.index('id="leaderboard"')
    end = index.index("</table>", start)
    leaderboard = index[start:end]
    assert "Doomed" in leaderboard
    assert "FAILED" in leaderboard
    assert 'data-median-failed="true"' in leaderboard
    assert 'data-kpi="215.0"' in leaderboard
    assert "Failed runs" in leaderboard
    model_page = (out / "models" / "fake__doomed.html").read_text()
    assert "FAILED" in model_page
    assert "Failed runs: 2" in model_page


def test_failed_run_status_detail_on_run_and_model_pages(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model", "open", 101, "failed", 150, "kpi_floor")
    out = tmp_path / "out"
    build_site(results, out, site_dir=Path("site"))
    run_page = (out / "runs" / "fake__m1__seed-101.html").read_text()
    assert "Status: failed - kpi_floor." in run_page
    model_page = (out / "models" / "fake__m1.html").read_text()
    assert "failed - kpi_floor" in model_page


def test_validation_page_shows_failed_baseline_status_detail(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model One", "open", 101, "valid", 120)
    baseline_dir = results / "baselines"
    baseline_dir.mkdir(parents=True)
    baseline = {
        "seeds": [101],
        "scale": 1.0,
        "results": {
            "do_nothing": [{"seed": 101, "insurgents_remaining": 300}],
            "max_force": [
                {
                    "seed": 101,
                    "insurgents_remaining": 210,
                    "status": "failed",
                    "status_detail": "kpi_floor",
                }
            ],
        },
    }
    (baseline_dir / "summary.json").write_text(json.dumps(baseline))
    out = tmp_path / "out"
    build_site(results, out, site_dir=Path("site"))
    text = (out / "validation.html").read_text()
    assert "Status" in text
    assert "failed" in text
    assert "kpi_floor" in text
