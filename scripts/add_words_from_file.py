#!/usr/bin/env python3
import argparse
import json
import re
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path


ANKI_URL = "http://127.0.0.1:8765"
USER_AGENT = "Mozilla/5.0 (compatible; EVP-Importer/1.0)"


MANUAL = {
    "fierce determination": {
        "pos": "noun phrase",
        "meaning": "very strong and unwavering resolve to achieve something",
        "example": "Her fierce determination helped her finish the marathon despite the pain.",
    },
    "psychologically astute": {
        "pos": "adjective phrase",
        "meaning": "skilled at understanding people's thoughts, motives, and emotions",
        "example": "The counselor was psychologically astute and noticed what the student was avoiding.",
    },
}

POS_MAP = {
    "n": "noun",
    "v": "verb",
    "adj": "adjective",
    "adv": "adverb",
    "u": "interjection",
}


def invoke(action, **params):
    payload = json.dumps({"action": action, "version": 6, "params": params}).encode(
        "utf-8"
    )
    req = urllib.request.Request(
        ANKI_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("error"):
        raise RuntimeError(f"{action}: {data['error']}")
    return data.get("result")


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))


def clean_text(s):
    return " ".join(str(s or "").split())


def uniq(seq):
    seen = set()
    out = []
    for item in seq:
        t = clean_text(item)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def fallback_example(word, pos):
    low = (pos or "").lower()
    if low.startswith("verb"):
        return f"They {word} the issue before it became a crisis."
    if low.startswith("adjective"):
        return f"The report described the situation as {word}."
    if low.startswith("adverb"):
        return f"She responded {word} during the discussion."
    return f"The discussion focused on {word}."


def parse_dictionaryapi(term):
    q = urllib.parse.quote(term)
    data = get_json(f"https://api.dictionaryapi.dev/api/v2/entries/en/{q}")
    if not isinstance(data, list) or not data:
        return None

    entry = data[0]
    meanings = entry.get("meanings") or []

    pos = ""
    meaning = ""
    example = ""
    syn = []
    ant = []

    for m in meanings:
        if not pos and m.get("partOfSpeech"):
            pos = clean_text(m["partOfSpeech"])
        syn.extend(m.get("synonyms") or [])
        ant.extend(m.get("antonyms") or [])

        defs = m.get("definitions") or []
        if defs and not meaning:
            d0 = defs[0]
            meaning = clean_text(d0.get("definition", ""))
            example = clean_text(d0.get("example", ""))
            syn.extend(d0.get("synonyms") or [])
            ant.extend(d0.get("antonyms") or [])

        if not example:
            for d in defs:
                ex = clean_text(d.get("example", ""))
                if ex:
                    example = ex
                    break

    if not meaning:
        return None

    syn = uniq(syn)
    ant = uniq(ant)

    if not example:
        example = fallback_example(term, pos)

    return {
        "PartOfSpeech": pos,
        "MeaningEnglish": meaning,
        "ExampleSentence": example,
        "Synonyms": "; ".join(syn[:8]),
        "Antonyms": "; ".join(ant[:8]),
        "source": "dictionaryapi",
    }


def parse_datamuse(term):
    q = urllib.parse.quote(term)
    data = get_json(f"https://api.datamuse.com/words?sp={q}&md=d&max=8")
    if not isinstance(data, list) or not data:
        return None

    for item in data:
        defs = item.get("defs") or []
        if not defs:
            continue
        raw = defs[0]
        if "\t" in raw:
            pos_code, gloss = raw.split("\t", 1)
        else:
            pos_code, gloss = "", raw
        meaning = clean_text(gloss)
        if not meaning:
            continue
        pos = POS_MAP.get(pos_code.strip(), "")
        return {
            "PartOfSpeech": pos,
            "MeaningEnglish": meaning,
            "ExampleSentence": fallback_example(term, pos),
            "Synonyms": "",
            "Antonyms": "",
            "source": "datamuse",
        }
    return None


def normalize_terms(path):
    lines = [clean_text(x) for x in Path(path).read_text(encoding="utf-8").splitlines()]
    terms = [x for x in lines if x]
    out = []
    seen = set()
    for t in terms:
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
    return out


def main():
    parser = argparse.ArgumentParser(
        description="Add English vocabulary words from a file into Anki."
    )
    parser.add_argument("--file", required=True, help="One word/phrase per line")
    parser.add_argument("--model", default="English Vocabulary Pro")
    parser.add_argument("--deck", default="English Vocabulary Pro")
    args = parser.parse_args()

    terms = normalize_terms(args.file)
    if not terms:
        raise RuntimeError("No words found in input file")

    version = invoke("version")
    models = invoke("modelNames")
    if args.model not in models:
        raise RuntimeError(f"Model not found: {args.model}")

    invoke("createDeck", deck=args.deck)

    existing_words = set()
    note_ids = invoke("findNotes", query=f'note:"{args.model}"')
    if note_ids:
        for start in range(0, len(note_ids), 250):
            chunk = note_ids[start : start + 250]
            infos = invoke("notesInfo", notes=chunk)
            for info in infos:
                w = clean_text(info.get("fields", {}).get("Word", {}).get("value", ""))
                if w:
                    existing_words.add(w.lower())

    notes = []
    source_count = {"dictionaryapi": 0, "datamuse": 0, "manual": 0}
    unresolved = []
    skipped = []

    for term in terms:
        if term.lower() in existing_words:
            skipped.append(term)
            continue

        parsed = None
        try:
            parsed = parse_dictionaryapi(term)
        except Exception:
            parsed = None

        if not parsed:
            try:
                parsed = parse_datamuse(term)
            except Exception:
                parsed = None

        if not parsed and term.lower() in MANUAL:
            m = MANUAL[term.lower()]
            parsed = {
                "PartOfSpeech": m["pos"],
                "MeaningEnglish": m["meaning"],
                "ExampleSentence": m["example"],
                "Synonyms": "",
                "Antonyms": "",
                "source": "manual",
            }

        if not parsed:
            parsed = {
                "PartOfSpeech": "",
                "MeaningEnglish": f"A word/phrase used in English: {term}.",
                "ExampleSentence": f"The discussion focused on {term}.",
                "Synonyms": "",
                "Antonyms": "",
                "source": "manual",
            }
            unresolved.append(term)

        source_count[parsed["source"]] += 1

        notes.append(
            {
                "deckName": args.deck,
                "modelName": args.model,
                "fields": {
                    "Word": term,
                    "IPA": "",
                    "Audio": "",
                    "PartOfSpeech": parsed["PartOfSpeech"],
                    "MeaningEnglish": parsed["MeaningEnglish"],
                    "NativeMeaning": "",
                    "ExampleSentence": parsed["ExampleSentence"],
                    "ExampleTranslation": "",
                    "Collocations": "",
                    "Synonyms": parsed["Synonyms"],
                    "Antonyms": parsed["Antonyms"],
                    "WordFamily": "",
                    "MemoryTip": "",
                    "ImageHint": "",
                    "CEFR": "",
                },
                "tags": ["evp", "bulk-import", str(date.today())],
                "options": {"allowDuplicate": False, "duplicateScope": "deck"},
            }
        )

    added = 0
    failed = []
    for start in range(0, len(notes), 100):
        chunk = notes[start : start + 100]
        result = invoke("addNotes", notes=chunk)
        for note_obj, note_id in zip(chunk, result):
            if note_id is None:
                failed.append(note_obj["fields"]["Word"])
            else:
                added += 1

    print(f"AnkiConnect v{version}")
    print(f"Input words: {len(terms)}")
    print(f"Skipped existing: {len(skipped)}")
    print(f"Added: {added}")
    print(f"Failed: {len(failed)}")
    print(f"Sources: {source_count}")
    if unresolved:
        print("Fallback meaning used for:", ", ".join(unresolved))
    if failed:
        print("Failed words:", ", ".join(failed))


if __name__ == "__main__":
    main()
