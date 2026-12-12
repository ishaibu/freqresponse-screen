"""Dashboard, CLI and repository hygiene."""

import json
import re
from pathlib import Path

import pytest

from freqresponse_screen import __version__, cli, dashboard
from freqresponse_screen.scenario import Event
from freqresponse_screen.screen import screen

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def results():
    # main event and every unit trip; tiny scans keep the test quick
    return screen(main_event=Event("gen_trip", 38), main_step=1, loss_sizes=(400,),
                  trip_sizes=(300,), order=(30, 31, 32, 33, 34, 35, 36, 37, 38),
                  scans=False)


def test_results_shape(results):
    assert results["version"] == __version__
    assert len(results["unit_trips"]) == 9
    assert results["main"]["ibr_units"] == [30]
    assert results["steps"][0]["share_pct"] == 0.0
    assert 0 < results["steps"][1]["share_pct"] < results["steps"][-1]["share_pct"] < 100
    json.dumps(results)                      # JSON-ready


def test_dashboard(results):
    html = dashboard.render(results)
    assert html.startswith("<!DOCTYPE html>")
    assert "#3d2c1e" in html and "#2a1e14" in html            # suite sidebar color
    assert "Frequency response dashboard" in html
    footer = (f"Screening only · FreqResponse-Screen v{__version__} · Developed by Shaibu "
              "Ibrahim, P.E. · Cite: <a href='https://doi.org/10.5281/zenodo.24898826' "
              "target='_blank' rel='noopener'>doi:10.5281/zenodo.24898826</a> · Data: "
              "<a href='https://doi.org/10.5281/zenodo.25109331' target='_blank' "
              "rel='noopener'>doi:10.5281/zenodo.25109331</a> · GPL-3.0-or-later")
    assert footer in html
    assert "ShaiLearning" not in html and "shailearning" not in html.lower()
    assert "function placeLabel" in html                     # labels kept off the curves
    assert "heat tr" in html and "max-width:640px" in html     # phone layout of the scan maps
    assert "prefers-reduced-motion" in html and "@media print" in html
    assert "prefers-color-scheme:dark" in html and "max-width:640px" in html
    data = re.search(r"<script type='application/json' id='frs-data'>(.*?)</script>", html, re.S)
    assert json.loads(data.group(1).replace("<\\/", "</"))["main"]
    assert "not the criteria of any ISO, RTO, utility or regional UFLS program" in html


def test_dashboard_v02_parts(results):
    html = dashboard.render(results)
    assert "class='morebtn'" in html and "id='more-menu'" in html      # phone All menu
    assert "Governor headroom" in html and "Load frequency damping" in html and "FFR battery" in html
    assert "function trend(" in html                                    # trend chart code


def test_cli_new_options(tmp_path):
    p = cli.build_parser().parse_args(["run", "--ffr-mw", "200", "--gov-headroom", "0.1",
                                       "--load-damping", "1", "--no-scan"])
    s = cli._settings(p)
    assert s.model.ffr_mw == 200 and s.model.gov_headroom == 0.1 and s.model.load_damping == 1


def test_no_unfilled_placeholders():
    """Release guard: the dataset DOI must be filled in everywhere before release."""
    bad = []
    for f in [ROOT / "README.md", ROOT / "CITATION.cff", ROOT / "examples" / "colab_quickstart.ipynb"]:
        if any(k in f.read_text(encoding="utf-8") for k in ("DATASET_DOI", "DSBADGE_DOI")):
            bad.append(f.name)
    assert not bad, f"replace DATASET_DOI in: {bad}"


def test_cli_version(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert __version__ in capsys.readouterr().out


def test_cli_errors():
    assert cli.main(["run", "--event", "gen_loss", "--no-scan", "--quiet"]) == 2   # no --mw
    assert cli.main(["run", "--event", "load_trip", "--mw", "2000", "--no-scan", "--quiet"]) == 2


def test_cli_render(tmp_path, results):
    p = tmp_path / "r.json"
    p.write_text(json.dumps(results))
    out = tmp_path / "r.html"
    assert cli.main(["render", str(p), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")


# ---- repository hygiene ------------------------------------------------------------
SUFFIXES = {".py", ".md", ".yaml", ".yml", ".toml", ".cff", ".txt", ".html", ".json"}
PATTERNS = [re.compile(r"\bW\d{1,2}(-\d+)?\b"), re.compile(r"\bD\d{1,2}\b"),
            re.compile(r"(?<![\"'])\bT\d{1,2}\b(?![\"'])"), re.compile(r"build[ -]plan", re.I),
            re.compile(r"\bweek \d", re.I), re.compile(r"shailearning", re.I)]


def test_no_private_labels():
    bad = []
    for f in ROOT.rglob("*"):
        rel = f.relative_to(ROOT)
        if (f.is_dir() or f.suffix not in SUFFIXES or f.name == Path(__file__).name
                or any(part.startswith(".") for part in rel.parts[:-1])   # .venv, .git, ...
                or set(rel.parts) & {"__pycache__", "build", "dist", "venv", "env"}
                or any(p.endswith(".egg-info") for p in rel.parts)):
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        bad += [f"{rel}: {p.pattern}" for p in PATTERNS if p.search(text)]
    assert not bad, bad
