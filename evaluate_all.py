"""Run all checks on every run in Logs/, and collect the results in results.csv.

Usage: python evaluate_all.py

For each MTP output (solo_output.txt and *_stage2_output.txt) of each run, it runs the hand-written and the
generated tests (which check the syntax first, if the ANTLR jar is in the project). For a task without tests
(whole_rfc), it only checks the syntax, and saves the errors as <name>_syntax.txt. The full test output is
saved next to the program, as <name>_tests.txt and <name>_generated_tests.txt.
"""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

from check_syntax import ANTLR_JAR, find_errors

NEW_RUNS = 0  # how many times to run run.py first, for each model (needs OPENROUTER_API_KEY)
MODELS = [     # OpenRouter model IDs to generate with
    "nvidia/nemotron-3.5-super-vl:free",
    # "z-ai/glm-5.3:free",           # failed with error 429 (rate limit) on 2026-12-18
    # "google/gemma-4-31b-it:free",  # same
]
RESULTS_FILE = "results.csv"


def run_tests(program, task, tests_file, save_to):
    """Run run_tests.py, save its output, and return (syntax, status, tests passed, number of tests)."""
    result = subprocess.run([sys.executable, "run_tests.py", program, task, tests_file], capture_output=True, text=True)
    output = result.stdout + result.stderr
    save_to.write_text(output, encoding="utf-8")
    lines = output.strip().splitlines() or ["no output"]

    syntax = "not checked"
    if lines[0] == "Syntax: OK":
        syntax = "valid"
    elif lines[0].startswith("Syntax: failed"):
        syntax = "invalid"

    if lines[-1].endswith("tests passed"):          # for example "9/10 tests passed"
        passed, total = lines[-1].split()[0].split("/")
        return syntax, "executed", passed, total
    # Not executed: the status is the line that says why, for example "Compile: failed, tests not executed"
    status = [line for line in lines if "not executed" in line.lower()] or [lines[-1]]
    return syntax, status[0], "", ""


def check_syntax(program, save_to):
    """Check only the syntax, save the errors, and return "valid", "invalid" or "not checked"."""
    if not Path(ANTLR_JAR).exists():
        return "not checked"
    errors = find_errors(program.read_text(encoding="utf-8"))
    save_to.write_text("\n".join(errors), encoding="utf-8")
    return "invalid" if errors else "valid"


for model in MODELS:
    for i in range(NEW_RUNS):
        print(f"Generation run {i + 1} of {NEW_RUNS} with {model}", flush=True)
        # If one fails, go on with the next
        subprocess.run([sys.executable, "run.py"], stdout=subprocess.DEVNULL, env={**os.environ, "OPENROUTER_MODEL": model})

rows = []
for log_dir in sorted(Path("Logs").iterdir()):
    if not (log_dir / "calls.jsonl").exists():  # not a run on the task
        continue
    calls = [json.loads(line) for line in (log_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    task = "Tasks/" + calls[0].get("task", "fast_retransmit")  # runs before 2026-12-18 did not record the task

    for program in sorted(log_dir.glob("solo_output.txt")) + sorted(log_dir.glob("*_stage2_output.txt")):
        name = program.name.replace("_output.txt", "")           # solo, C++_stage2, ...
        approach = name.split("_")[0]                              # solo, C++, ...
        my_calls = [call for call in calls if call["name"].split("_")[0] == approach]  # both stages
        print(log_dir.name, name, flush=True)

        if Path(task, "tests.cpp").exists():
            syntax, status, passed, total = run_tests(program, task, "tests.cpp", log_dir / f"{name}_tests.txt")
            _, _, generated_passed, generated_total = run_tests(
                program, task, "generated_tests.cpp", log_dir / f"{name}_generated_tests.txt")
        else:
            syntax = check_syntax(program, log_dir / f"{name}_syntax.txt")
            status, passed, total, generated_passed, generated_total = "no tests for this task", "", "", "", ""

        rows.append({
            "run": log_dir.name,
            "task": calls[0].get("task", "fast_retransmit"),
            "approach": approach,
            "template": calls[0].get("template", "prompt.jinja"),
            "model": calls[0]["model"],
            "input_tokens": sum(call["input_tokens"] or 0 for call in my_calls),
            "output_tokens": sum(call["output_tokens"] or 0 for call in my_calls),
            "cost": sum(call["cost"] or 0 for call in my_calls),
            "seconds": round(sum(call["seconds"] or 0 for call in my_calls), 1),
            "syntax": syntax,
            "status": status,
            "tests_passed": passed,
            "tests_total": total,
            "generated_passed": generated_passed,
            "generated_total": generated_total,
        })

        # Write after every program, so that nothing is lost if the script is stopped
        with open(RESULTS_FILE, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

print(f"Wrote {len(rows)} rows to {RESULTS_FILE}")
