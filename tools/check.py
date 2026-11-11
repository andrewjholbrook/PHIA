#!/usr/bin/env python3
"""Consistency checks for the repository. Exit 1 if any check fails.

    python3 tools/check.py

 1. derived/numbers_value.tex is what tools/relative_value.py computes from the pipelines' records now, and the
    statements that the paper makes in words about those records still hold (the script asserts them: which flag is
    the cheaper where, who flagged the first day of an episode).
 2. The code shared by the three level chains is the same file in each (level_engine.py, stress_test.py).
 3. The heat chain holds no copy of a smoke-chain file (it reads them in place).
 4. No macro is defined twice across the files the pipelines write (they are read together downstream).

The checks read what is in the directory; they do not rerun a pipeline. To test that the outputs follow from the code
and the raw inputs, use tools/rebuild_check.sh.
"""
import hashlib, pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PIPE, TOOLS = ROOT / "pipelines", ROOT / "tools"

results = []
def check(name, ok, detail=""):
    results.append(ok)
    print(("ok    " if ok else "FAIL  ") + name + (("\n        " + detail.replace("\n", "\n        ")) if detail and not ok else ""))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def run(*args):
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()

# 1
ok, out = run(TOOLS / "relative_value.py", "--check")
check("derived/numbers_value.tex is current, and the worded claims hold", ok, out)

# 2
LEVEL = ["AQI26_Retrospective", "HEAT26_Retrospective", "NORO26_Retrospective"]
for f in ["level_engine.py", "stress_test.py"]:
    hs = {r: sha(PIPE / r / "code" / f) for r in LEVEL}
    check(f"{f} is identical in the three level chains", len(set(hs.values())) == 1, str(hs))

# 3
smoke = {sha(p) for sub in ("data/processed", "data/external") for p in (PIPE / "AQI26_Retrospective" / sub).glob("*") if p.is_file()}
copies = [str(p.relative_to(ROOT)) for p in (PIPE / "HEAT26_Retrospective" / "data" / "external").glob("*") if p.is_file() and sha(p) in smoke]
check("the heat chain holds no copy of a smoke-chain file", not copies, "\n".join(copies))

# 4
macro_files = sorted(p for p in PIPE.glob("*/tex/*.tex") if "\\newcommand" in p.read_text()) + [ROOT / "derived" / "numbers_value.tex"]
seen, dup = {}, []
for p in macro_files:
    f = str(p.relative_to(ROOT))
    for name in re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", p.read_text()):
        if name in seen:
            dup.append(f"\\{name}: {seen[name]} and {f}")
        seen[name] = f
check(f"no macro is defined twice ({len(seen):,} macros in {len(macro_files)} files)", not dup, "\n".join(dup[:20]))

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)
