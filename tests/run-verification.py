"""Visualization, configuration and Stage 1–6 verification runner; uses only the Python standard library.
Run from the project root with JAVA_HOME and NETLOGO_DIR set. Never runs pilots.
Historical XML stays untouched; generated copies pin missing Stage 4/6 settings.
"""
import csv
import hashlib
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent.parent
out = root / (sys.argv[1] if len(sys.argv) > 1 else "results/stage-6-verification/run-1")
out.mkdir(parents=True, exist_ok=False)  # Keep earlier evidence intact.
netlogo = Path(os.environ["NETLOGO_DIR"]) / "netlogo-headless.sh"
# The older XML predates obstacles. These are fixed verification values,
# not values read from the current widgets or configuration recommendations.
missing_settings = {
    "adaptive-suppression-angle": "45",
    "environment": '\"E0\"', "obstacle-radius-factor": "0.5",
    "obstacle-distance-factor": "3", "lookahead-distance": "3",
    "safety-margin": "0.5", "angular-ring-spacing": "5",
    "azimuth-arc-spacing": "5", "contact-clearance": "1.0E-8",
}
fixtures = ["visualization", "configuration", "configuration-overrides", "stage-6", "stage-3-regression", "stage-4-regression",
            "behaviorspace-smoke", "behaviorspace-success-smoke",
            "behaviorspace-obstacle-smoke", "behaviorspace-adaptive-smoke"]
summary = []
# A direct API fixture runs outside BehaviorSpace to exercise real marker creation.
java = Path(os.environ["JAVA_HOME"]) / "bin/java"
jar = Path(os.environ["NETLOGO_DIR"]) / "lib/app/netlogo-7.0.4.jar"
api_log = out / "visualization-api.txt"
with api_log.open("w") as stream:
    result = subprocess.run([str(java), "-Dorg.nlogo.is3d=true", "--class-path", str(jar),
                             str(root / "tests/VisualizationCheck.java"), str(root / "project.nlogox3d")],
                            cwd=root, stdout=stream, stderr=subprocess.STDOUT)
log = api_log.read_text()
assert result.returncode == 0, log
assert log.count("PASS visualization replay:") == 12, log
assert "PASS visualization API:" in log, log
summary.append("PASS visualization API: analytical arrows and 12 exact paired replays, setup + every tick through 30, including RNG")
print(summary[-1], flush=True)
for name in fixtures:
    tree = ET.parse(root / "tests" / (name + ".xml"))
    experiment = tree.getroot().find("experiment")
    constants = experiment.find("constants")
    present = {v.attrib["variable"] for v in constants}
    added = []
    for key, value in missing_settings.items():
        if key not in present:
            entry = ET.SubElement(constants, "enumeratedValueSet", variable=key)
            ET.SubElement(entry, "value", value=value)
            added.append(key)
    metrics = experiment.find("metrics")
    for reporter in ["run-configuration", "configuration-values", "informed-zero-influence-agent-ticks",
                     "mean-informed-normal-influence", "fraction-informed-normal-zero-influence"]:
        if reporter not in [m.text for m in metrics]:
            ET.SubElement(metrics, "metric").text = reporter
    xml = out / (name + ".xml")
    tree.write(xml, encoding="utf-8", xml_declaration=True)
    table = out / (name + ".csv")
    transcript = out / (name + ".txt")
    command = ["bash", str(netlogo), "--3D", "--model", str(root / "project.nlogox3d"),
               "--setup-file", str(xml), "--threads", "1", "--table", str(table)]
    with transcript.open("w") as stream:
        result = subprocess.run(command, cwd=root, stdout=stream, stderr=subprocess.STDOUT)
    log = transcript.read_text()
    assert result.returncode == 0, (name, result.returncode, log)
    lines = table.read_text().splitlines()
    header = next(i for i, line in enumerate(lines) if line.startswith('"[run number]"'))
    reader = csv.DictReader(io.StringIO("\n".join(lines[header:])))
    rows = list(reader)
    assert not any(word in (log + table.read_text()).lower()
                   for word in ["exception", "runtime error", "error while", "[error]"]), name
    assert all(None not in row and all(v is not None for v in row.values()) for row in rows), name
    # Inspect the actual setup/final globals, not just BehaviorSpace's input columns.
    for row in rows:
        assert row["run-configuration"] == row["configuration-values"], row
        actual = dict(re.findall(r'\["?([a-z?-]+)"? ([^\[\]]+)\]', row["run-configuration"]))
        assert len(actual) == 31, actual
        for key, value in actual.items():
            if key in ("strategy", "environment"):
                assert value.strip('"') == row[key], (key, value, row[key])
            else:
                assert float(value) == float(row[key]), (key, value, row[key])
    if name == "visualization":
        assert len(rows) == 1 and rows[0]["count direction-markers"] == "0", rows
        assert "PASS visualization: BehaviorSpace suppresses markers with switch on." in log, log
        assert "PASS visualization: component membership/counts" in log, log
        assert rows[0]["count boids"] == "25" and rows[0]["ticks"] == "1", rows
        detail = "analytical components, periodic centres/fallback and headless marker suppression"
    elif name == "configuration":
        assert len(rows) == 1 and rows[0]["configuration-checks-completed?"] == "true", rows
        assert rows[0]["count boids"] == "100" and rows[0]["ticks"] == "1", rows
        assert "PASS configuration lifecycle:" in log, log
        detail = "defaults, repeat setup, explicit restoration and raw-clear recovery; completion true"
    elif name == "configuration-overrides":
        assert len(rows) == 4 and {r["seed"] for r in rows} == {"0", "17"}, rows
        assert log.count("PASS BehaviorSpace configuration:") == 4, log
        for row in rows:
            assert row["configuration-checks-completed?"] == "true", row
            assert row["ticks"] == "4" and row["run-outcome"] == "timeout", row
            assert row["acquisition-tick-for-export"] == "" and row["observed-agent-ticks"] == "32", row
        detail = "4 runs, both seeds repeated, eleven valid zeros and all nondefaults preserved; completion flags true"
    elif name == "stage-6":
        assert len(rows) == 1 and rows[0]["stage-6-checks-completed?"] == "true", rows
        assert rows[0]["stage-5-checks-completed?"] == "true", rows
        assert rows[0]["count boids"] == "25" and rows[0]["ticks"] == "1", rows
        assert "PASS: all stage 1 through stage 6 checks." in log, log
        for stage in range(1, 9):
            assert f"PASS S5-{stage:02d}:" in log, log
        for stage in range(1, 7):
            assert f"PASS S6-{stage:02d}:" in log, log
        detail = "all Stages 1–6 assertions; completion flags true; N=25, tick=1"
    elif name == "stage-3-regression":
        assert len(rows) == 1 and rows[0]["count boids"] == "25" and rows[0]["ticks"] == "31", rows
        assert "PASS: all 25 baseline positions and headings exactly match Stage 2 at tick 30 (seed 100)." in log, log
        detail = "exact Stage 2 snapshot at tick 30; exported N=25, tick=31 (no completion flag in historical XML)"
    elif name == "stage-4-regression":
        assert len(rows) == 2 and {r["strategy"] for r in rows} == {"baseline", "static"}, rows
        assert all(r["stage-4-regression-completed?"] == "true" and r["count boids"] == "25" for r in rows), rows
        assert log.count("exactly matches preserved Stage 3") == 2, log
        detail = "both exact Stage 3 snapshots at tick 30; two completion flags true"
    else:
        success = name == "behaviorspace-success-smoke"
        adaptive = name == "behaviorspace-adaptive-smoke"
        expected_rows = 6 if adaptive else (2 if success else (8 if "obstacle" in name else 16))
        assert len(rows) == expected_rows and len({r["[run number]"] for r in rows}) == expected_rows, rows
        for row in rows:
            assert row["run-outcome"] == ("success" if success else "timeout"), row
            assert row["ticks"] == ("2" if success else "3"), row
            assert row["acquisition-tick-for-export"] == ("2" if success else ""), row
            assert row["count boids"] == row["boid-count"], row
            assert int(row["observed-agent-ticks"]) == int(row["boid-count"]) * int(row["ticks"]), row
            assert row["total-reconnections"] == "0", row
            n = int(row["boid-count"])
            fraction = float(row["requested-informed-proportion"])
            informed = int(n * fraction + 0.5) if row["strategy"] != "baseline" else 0
            assert int(row["informed-count"]) == informed, row
            assert 0 <= float(row["polarization"]) <= 1 + 1e-8, row
            assert 0 < float(row["connectivity"]) <= 1, row
            eligible = int(row["informed-normal-agent-ticks"])
            zeros = int(row["informed-zero-influence-agent-ticks"])
            assert 0 <= zeros <= eligible <= informed * int(row["ticks"]), row
            if eligible == 0:
                assert row["mean-informed-normal-influence"] == row["fraction-informed-normal-zero-influence"] == "", row
            else:
                applied = float(row["total-applied-directional-weight"])
                assert abs(float(row["mean-informed-normal-influence"]) - applied / eligible) < 1e-12, row
                assert abs(float(row["fraction-informed-normal-zero-influence"]) - zeros / eligible) < 1e-12, row
                assert 0 <= applied <= eligible * float(row["base-influence-weight"]) + 1e-8, row
        if adaptive:
            assert {(r["strategy"], r["environment"]) for r in rows} == {
                (s, e) for s in ["baseline", "static", "adaptive"] for e in ["E0", "E1"]}, rows
            assert all(r["run-outcome"] != "running" for r in rows), rows
            assert all(float(r["total-obstacle-threats"]) > 0 for r in rows if r["environment"] == "E1"), rows
        detail = f"{len(rows)} final rows; outcome/tick/acquisition, population, informed counts, agent-ticks, reconnections and metric bounds checked"
    message = f"PASS {name}: {detail}; pinned missing settings: {added}"
    print(message, flush=True)
    summary.append(message)
manifest = root / "results/stage-6-verification/preserved-sha256.json"
if manifest.exists():
    expected = json.loads(manifest.read_text())
    for name, digest in expected.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
    summary.append(f"PASS preservation: {len(expected)} unchanged historical fixtures/configurations, TASK and earlier results")
(out / "inspection.txt").write_text("\n".join(summary) + "\n")
print(summary[-1], flush=True)
