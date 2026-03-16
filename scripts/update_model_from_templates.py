#!/usr/bin/env python3
import argparse
import json
import urllib.request
from pathlib import Path


ANKI_URL = "http://127.0.0.1:8765"


def invoke(action, **params):
    payload = json.dumps({"action": action, "version": 6, "params": params}).encode(
        "utf-8"
    )
    req = urllib.request.Request(
        ANKI_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("error"):
        raise RuntimeError(f"{action}: {data['error']}")
    return data.get("result")


def main():
    parser = argparse.ArgumentParser(
        description="Update Anki model template and styling from local files."
    )
    parser.add_argument(
        "--model",
        default="English Vocabulary Pro",
        help="Anki model name (default: English Vocabulary Pro)",
    )
    parser.add_argument(
        "--template",
        default="Meaning/Context -> Word (Single)",
        help="Template name to update",
    )
    parser.add_argument(
        "--templates-dir",
        default="templates",
        help="Folder containing front.html, back.html, styling.css",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    templates_dir = repo_root / args.templates_dir
    front_path = templates_dir / "front.html"
    back_path = templates_dir / "back.html"
    css_path = templates_dir / "styling.css"

    if not front_path.exists() or not back_path.exists() or not css_path.exists():
        raise RuntimeError(
            "Missing template files. Expected front.html, back.html, styling.css "
            f"in {templates_dir}"
        )

    front = front_path.read_text(encoding="utf-8")
    back = back_path.read_text(encoding="utf-8")
    css = css_path.read_text(encoding="utf-8")

    models = invoke("modelNames")
    if args.model not in models:
        raise RuntimeError(f"Model not found: {args.model}")

    template_map = invoke("modelTemplates", modelName=args.model)
    if args.template not in template_map:
        available = ", ".join(template_map.keys())
        raise RuntimeError(
            f"Template not found: {args.template}. Available: {available}"
        )

    invoke(
        "updateModelTemplates",
        model={
            "name": args.model,
            "templates": {
                args.template: {"Front": front, "Back": back},
            },
        },
    )

    # Compatible with different AnkiConnect versions
    try:
        invoke("updateModelStyling", model={"name": args.model, "css": css})
    except RuntimeError:
        invoke("updateModelStyling", modelName=args.model, css=css)

    updated_templates = invoke("modelTemplates", modelName=args.model)
    updated_css = invoke("modelStyling", modelName=args.model).get("css", "")

    ok_front = updated_templates[args.template].get("Front", "") == front
    ok_back = updated_templates[args.template].get("Back", "") == back
    ok_css = updated_css == css

    print(f"Model: {args.model}")
    print(f"Template: {args.template}")
    print(f"Front updated: {ok_front}")
    print(f"Back updated: {ok_back}")
    print(f"Styling updated: {ok_css}")


if __name__ == "__main__":
    main()
