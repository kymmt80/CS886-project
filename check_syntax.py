"""Count the syntax errors in the generated MTP code, using ANTLR and the MTP grammar.

Usage: python check_syntax.py [log folder]     (default: the newest folder in Logs)
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ANTLR_JAR = "antlr-4.13.2-complete.jar"
GRAMMAR_FILE = "Inputs/mtp_grammar.txt"
START_RULE = "initial"


def find_errors(code):
    """Return the list of syntax errors ANTLR reports for the code."""
    # Blank out markdown fences (```), keeping the line numbers the same
    lines = ["" if line.startswith("```") else line for line in code.splitlines()]

    with tempfile.TemporaryDirectory() as tmp:
        # ANTLR requires the file name to match the grammar name
        grammar = Path(tmp) / "MTP.g4"
        grammar.write_text(Path(GRAMMAR_FILE).read_text(encoding="utf-8"), encoding="utf-8")
        source = Path(tmp) / "code.txt"
        source.write_text("\n".join(lines), encoding="utf-8")

        result = subprocess.run(
            ["java", "-cp", ANTLR_JAR, "org.antlr.v4.gui.Interpreter", grammar, START_RULE, source],
            capture_output=True,
            text=True,
        )

    # Syntax errors look like "line 3:10 ...". An "error(...)" is a problem with the grammar.
    if result.returncode != 0 or "error(" in result.stderr:
        raise SystemExit(f"ANTLR failed:\n{result.stderr}")
    return [line for line in result.stderr.splitlines() if line.startswith("line ")]


if __name__ == "__main__":
    if not Path(ANTLR_JAR).exists():
        raise SystemExit(f"{ANTLR_JAR} not found, get it from https://www.antlr.org/download/{ANTLR_JAR}")

    log_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else max(Path("Logs").iterdir())
    # Only these outputs are MTP, the stage1 outputs are in the target language
    files = sorted(log_dir.glob("solo_output.txt")) + sorted(log_dir.glob("*_stage2_output.txt"))

    correct = 0
    for file in files:
        code = file.read_text(encoding="utf-8")
        errors = find_errors(code)
        if not code.strip():
            errors = ["empty output"]
        correct += not errors
        print(f"{file.name}: {'OK' if not errors else f'{len(errors)} error(s)'}")
        for error in errors:
            print(f"    {error}")

    print(f"\n{correct}/{len(files)} files are syntactically correct")
