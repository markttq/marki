#!/usr/bin/env python3
import argparse
import base64
import json
import os
import subprocess
import tempfile
import urllib.request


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
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("error"):
        raise RuntimeError(f"{action}: {data['error']}")
    return data.get("result")


def sanitize(name):
    out = []
    for ch in name.lower().strip():
        out.append(ch if ch.isalnum() else "_")
    s = "".join(out)
    while "__" in s:
        s = s.replace("__", "_")
    return s.strip("_") or "term"


def clean(s):
    return " ".join(str(s or "").split())


def main():
    parser = argparse.ArgumentParser(
        description="Generate UK pronunciation audio and update Anki Audio field."
    )
    parser.add_argument("--model", default="English Vocabulary Pro")
    parser.add_argument("--deck", default="English Vocabulary Pro")
    parser.add_argument("--voice", default="Daniel")
    parser.add_argument("--rate", default="160")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Regenerate audio for all notes (default: only missing Audio)",
    )
    args = parser.parse_args()

    _ = invoke("version")
    ids = invoke("findNotes", query=f'deck:"{args.deck}" note:"{args.model}"')
    if not ids:
        print("No notes found.")
        return

    infos = []
    for start in range(0, len(ids), 250):
        infos.extend(invoke("notesInfo", notes=ids[start : start + 250]))

    targets = []
    for info in infos:
        word = clean(info.get("fields", {}).get("Word", {}).get("value", ""))
        audio = clean(info.get("fields", {}).get("Audio", {}).get("value", ""))
        if not word:
            continue
        if args.all or not audio:
            targets.append((info["noteId"], word))

    updated = 0
    failed = []

    for note_id, word in targets:
        filename = f"evp_uk_{sanitize(word)}_{note_id}.m4a"

        with tempfile.TemporaryDirectory() as tmpd:
            aiff_path = os.path.join(tmpd, "tts.aiff")
            m4a_path = os.path.join(tmpd, "tts.m4a")
            try:
                subprocess.run(
                    [
                        "say",
                        "-v",
                        args.voice,
                        "-r",
                        str(args.rate),
                        "-o",
                        aiff_path,
                        word,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                subprocess.run(
                    ["afconvert", "-f", "m4af", "-d", "aac", aiff_path, m4a_path],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                with open(m4a_path, "rb") as f:
                    data_b64 = base64.b64encode(f.read()).decode("ascii")

                invoke("storeMediaFile", filename=filename, data=data_b64)
                invoke(
                    "updateNoteFields",
                    note={"id": note_id, "fields": {"Audio": f"[sound:{filename}]"}},
                )
                updated += 1
            except Exception as e:
                failed.append((word, str(e)))

    print(f"Total notes: {len(infos)}")
    print(f"Target notes: {len(targets)}")
    print(f"Audio updated: {updated}")
    print(f"Failed: {len(failed)}")
    if failed:
        print("First failures:")
        for word, err in failed[:10]:
            print(f"- {word}: {err}")


if __name__ == "__main__":
    main()
