from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

TEMPLATE_DIR = "Templates"
# prompt.jinja: stage 1 gets the MTP declarations
# prompt_neutral_stage1.jinja: stage 1 gets a description of the task without any MTP
TEMPLATE_NAME = "prompt_neutral_stage1.jinja"
OUTPUT_FILE = "prompt.txt"
# A folder in Tasks/: "fast_retransmit" (has tests) or "whole_rfc" (no tests, only the syntax is checked)
TASK = "whole_rfc"

# Template variables filled with the contents of a file: variable name -> file path
FILES = {
    "rfc_document": "Inputs/rfc_document.txt",
    "mtp_grammar": "Inputs/mtp_grammar.txt",
    "mtp_documentation": "Inputs/semantics.md",
#    "mtp_examples": "Inputs/mtp_examples.txt",
    "mtp_declarations": f"Tasks/{TASK}/declarations.mtp",
    "task_description": f"Tasks/{TASK}/description.txt",
    "intermediate_code": "Inputs/intermediate_code.txt",
}

# Template variables filled with plain text: variable name -> value
VALUES = {
    "solo_run": True,  # True: RFC -> MTP directly, "stage" is ignored
    "stage": 1,  # 1: RFC -> target_language, 2: target_language -> MTP
    "target_language": "TODO",
}


def generate_prompt(**overrides):
    """Write the prompt to OUTPUT_FILE. Overrides replace entries in VALUES, e.g. stage=2."""
    # StrictUndefined raises an error if the template uses a variable not listed above
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), undefined=StrictUndefined)
    template = env.get_template(TEMPLATE_NAME)

    variables = {**VALUES, **overrides}
    for name, path in FILES.items():
        variables[name] = Path(path).read_text(encoding="utf-8")

    Path(OUTPUT_FILE).write_text(template.render(variables), encoding="utf-8")
    print(f"Wrote {OUTPUT_FILE}")


if __name__ == "__main__":
    generate_prompt()
