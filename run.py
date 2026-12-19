import json
from datetime import datetime
from pathlib import Path

from openrouter import send_prompt
from prompt_generator import FILES, OUTPUT_FILE, TASK, TEMPLATE_NAME, generate_prompt

# "NL" is a structured natural-language description (see the template)
# All approaches: RUN_DIRECT = True and TARGET_LANGUAGES = ["C++", "Python", "EFSM", "NL"]
RUN_DIRECT = True
TARGET_LANGUAGES = ["C++", "Python", "EFSM", "NL"]

# Each run saves its prompts and outputs in its own folder
log_dir = Path("Logs") / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
log_dir.mkdir(parents=True)


def run(name, **settings):
    """Generate a prompt, send it, and log the prompt, the output and the call's model, tokens, cost and time."""
    generate_prompt(**settings)
    prompt = Path(OUTPUT_FILE).read_text(encoding="utf-8")
    (log_dir / f"{name}_prompt.txt").write_text(prompt, encoding="utf-8")

    output, info = send_prompt()
    with open(log_dir / "calls.jsonl", "a", encoding="utf-8") as file:
        file.write(json.dumps({"name": name, "task": TASK, "template": TEMPLATE_NAME, **info}) + "\n")
    (log_dir / f"{name}_output.txt").write_text(output, encoding="utf-8")
    return output


# solo_run = True: RFC -> MTP
if RUN_DIRECT:
    solo_output = run("solo", solo_run=True)
    print(f"=== solo_run = True ===\n{solo_output}\n")

for language in TARGET_LANGUAGES:
    # solo_run = False, stage 1: RFC -> target_language, stored in the intermediate_code file
    stage1_output = run(f"{language}_stage1", solo_run=False, stage=1, target_language=language)
    Path(FILES["intermediate_code"]).write_text(stage1_output, encoding="utf-8")

    # solo_run = False, stage 2: target_language -> MTP, reads the intermediate_code file
    stage2_output = run(f"{language}_stage2", solo_run=False, stage=2, target_language=language)
    print(f"=== solo_run = False, {language} ===\n{stage2_output}\n")

print(f"Saved to {log_dir}")
