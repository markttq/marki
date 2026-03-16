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
        description="Export current Anki model templates and styling to files."
    )
    parser.add_argument(
        "--model",
        default="English Vocabulary Pro",
        help="Anki model name (default: English Vocabulary Pro)",
    )
    parser.add_argument(
        "--template",
        default="Meaning/Context -> Word (Single)",
        help="Template name to export",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    templates_dir = repo_root / "templates"
    templates_dir.mkdir(parents=True, exist_ok=True)

    version = invoke("version")
    models = invoke("modelNames")
    if args.model not in models:
        raise RuntimeError(f"Model not found: {args.model}")

    fields = invoke("modelFieldNames", modelName=args.model)
    all_templates = invoke("modelTemplates", modelName=args.model)
    styling = invoke("modelStyling", modelName=args.model).get("css", "")

    if args.template not in all_templates:
        available = ", ".join(all_templates.keys())
        raise RuntimeError(
            f"Template not found: {args.template}. Available: {available}"
        )

    selected = all_templates[args.template]

    (templates_dir / "front.html").write_text(
        selected.get("Front", ""), encoding="utf-8"
    )
    (templates_dir / "back.html").write_text(selected.get("Back", ""), encoding="utf-8")
    (templates_dir / "styling.css").write_text(styling, encoding="utf-8")

    snapshot = {
        "ankiConnectVersion": version,
        "model": args.model,
        "template": args.template,
        "fields": fields,
        "templateNames": list(all_templates.keys()),
        "front": selected.get("Front", ""),
        "back": selected.get("Back", ""),
        "css": styling,
    }
    (templates_dir / "model_snapshot.json").write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Connected to AnkiConnect v{version}")
    print(f"Model: {args.model}")
    print(f"Template: {args.template}")
    print(f"Fields: {len(fields)}")
    print(f"Wrote: {templates_dir / 'front.html'}")
    print(f"Wrote: {templates_dir / 'back.html'}")
    print(f"Wrote: {templates_dir / 'styling.css'}")
    print(f"Wrote: {templates_dir / 'model_snapshot.json'}")


if __name__ == "__main__":
    main()
