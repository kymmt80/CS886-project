"""Run the behavioral tests of a task on an MTP program.

Usage: python run_tests.py program.mtp [task folder] [tests file]
       (defaults: Tasks/fast_retransmit and tests.cpp; the generated tests are in generated_tests.cpp)
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from check_syntax import ANTLR_JAR, find_errors
from mtp_to_cpp import InvalidProgram, NotSupported, translate

TIMEOUT = 10  # seconds per test

program = Path(sys.argv[1]).read_text(encoding="utf-8")
task = Path(sys.argv[2] if len(sys.argv) > 2 else "Tasks/fast_retransmit")
tests_file = sys.argv[3] if len(sys.argv) > 3 else "tests.cpp"

# Remove markdown fences (```)
program = "\n".join("" if line.startswith("```") else line for line in program.splitlines())

# 1. Syntax
if Path(ANTLR_JAR).exists():
    errors = find_errors(program)
    if errors:
        raise SystemExit("Syntax: failed, tests not executed\n" + "\n".join(errors))
    print("Syntax: OK")
else:
    print(f"Syntax: NOT CHECKED, {ANTLR_JAR} not found")

# 2. Translate to C++
try:
    cpp = translate((task / "declarations.mtp").read_text(encoding="utf-8") + "\n" + program)
except NotSupported as e:
    raise SystemExit(f"Simulator: does not support {e}. Tests not executed, this is not a program error.")
except InvalidProgram as e:
    raise SystemExit(f"Translation: failed, tests not executed\n{e}")

with tempfile.TemporaryDirectory() as tmp:
    # 3. Compile
    (Path(tmp) / "program.h").write_text(cpp, encoding="utf-8")
    binary = Path(tmp) / "tests"
    command = ["g++", "-std=c++20", "-Werror=return-type", "-I.", f"-I{tmp}", task / tests_file, "-o", binary]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"Compile: failed, tests not executed\n{result.stderr}")
    print("Compile: OK")

    # 4. Run each test on its own, so that a crash only affects one test
    test_ids = subprocess.run([binary], capture_output=True, text=True).stdout.split()
    passed = 0
    for test_id in test_ids:
        try:
            result = subprocess.run([binary, test_id], capture_output=True, text=True, timeout=TIMEOUT)
            ok, details = result.returncode == 0, result.stdout or result.stderr
        except subprocess.TimeoutExpired:
            ok, details = False, "timeout"
        passed += ok
        print(f"{test_id}: {'pass' if ok else 'fail  ' + details.strip()}")
    print(f"\n{passed}/{len(test_ids)} tests passed")
