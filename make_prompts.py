"""Write the prompts of one run into a log folder, to send them by hand (for example in a chat window).

Usage: python make_prompts.py Logs/<folder> ["model name"]

First call: creates the folder with solo_prompt.txt and <language>_stage1_prompt.txt.
Save each answer next to its prompt, as solo_output.txt and <language>_stage1_output.txt.
Call it again with the same folder: writes <language>_stage2_prompt.txt for every stage 1 output found.
Save those answers as <language>_stage2_output.txt. evaluate_all.py then treats the folder like any other run.
The task and the template are the ones set in prompt_generator.py.
"""
import json
import sys
from pathlib import Path

from prompt_generator import FILES, OUTPUT_FILE, TASK, TEMPLATE_NAME, generate_prompt

TARGET_LANGUAGES = ["C++", "Python", "EFSM", "NL"]

log_dir = Path(sys.argv[1])
model = sys.argv[2] if len(sys.argv) > 2 else "unknown"


def write_prompt(name, **settings):
    generate_prompt(**settings)
    (log_dir / f"{name}_prompt.txt").write_text(Path(OUTPUT_FILE).read_text(encoding="utf-8"), encoding="utf-8")


if not log_dir.exists():
    log_dir.mkdir(parents=True)
    # Tokens, cost and time are not known for prompts sent by hand
    info = {"name": "manual", "task": TASK, "template": TEMPLATE_NAME, "model": model,
            "input_tokens": None, "output_tokens": None, "cost": None, "seconds": None}
    (log_dir / "calls.jsonl").write_text(json.dumps(info) + "\n", encoding="utf-8")
    write_prompt("solo", solo_run=True)
    for language in TARGET_LANGUAGES:
        write_prompt(f"{language}_stage1", solo_run=False, stage=1, target_language=language)

for language in TARGET_LANGUAGES:
    stage1_output = log_dir / f"{language}_stage1_output.txt"
    if stage1_output.exists():
        Path(FILES["intermediate_code"]).write_text(stage1_output.read_text(encoding="utf-8"), encoding="utf-8")
        write_prompt(f"{language}_stage2", solo_run=False, stage=2, target_language=language)

print(f"Prompts are in {log_dir}")
