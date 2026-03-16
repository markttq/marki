#!/usr/bin/env python3
import argparse
import base64
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import PurePosixPath


ANKI_URL = "http://127.0.0.1:8765"
USER_AGENT = "Mozilla/5.0 (compatible; EVP-Enricher/1.0)"

ARPABET_MAP = {
    "AA": "ɑ",
    "AE": "æ",
    "AH": "ə",
    "AO": "ɔ",
    "AW": "aʊ",
    "AY": "aɪ",
    "EH": "ɛ",
    "ER": "ɚ",
    "EY": "eɪ",
    "IH": "ɪ",
    "IY": "i",
    "OW": "oʊ",
    "OY": "ɔɪ",
    "UH": "ʊ",
    "UW": "u",
    "B": "b",
    "CH": "tʃ",
    "D": "d",
    "DH": "ð",
    "F": "f",
    "G": "ɡ",
    "HH": "h",
    "JH": "dʒ",
    "K": "k",
    "L": "l",
    "M": "m",
    "N": "n",
    "NG": "ŋ",
    "P": "p",
    "R": "ɹ",
    "S": "s",
    "SH": "ʃ",
    "T": "t",
    "TH": "θ",
    "V": "v",
    "W": "w",
    "Y": "j",
    "Z": "z",
    "ZH": "ʒ",
}

VOWELS = {
    "AA",
    "AE",
    "AH",
    "AO",
    "AW",
    "AY",
    "EH",
    "ER",
    "EY",
    "IH",
    "IY",
    "OW",
    "OY",
    "UH",
    "UW",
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
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("error"):
        raise RuntimeError(f"{action}: {data['error']}")
    return data.get("result")


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))


def get_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read(), resp.geturl(), resp.headers.get("Content-Type", "")


def clean(s):
    return " ".join(str(s or "").split())


def sanitize(name):
    out = []
    for ch in name.lower().strip():
        out.append(ch if ch.isalnum() else "_")
    s = "".join(out)
    while "__" in s:
        s = s.replace("__", "_")
    return s.strip("_") or "term"


def normalize_ipa_text(text):
    t = clean(text)
    if not t:
        return ""
    if (t.startswith("/") and t.endswith("/")) or (
        t.startswith("[") and t.endswith("]")
    ):
        return t
    return f"/{t}/"


def arpabet_to_ipa(pron):
    tokens = [t for t in (pron or "").split() if t]
    if not tokens:
        return ""

    parts = []
    primary_used = False

    for tok in tokens:
        m = re.match(r"^([A-Z]+)([012])?$", tok)
        if not m:
            continue
        base, stress = m.group(1), m.group(2)
        sym = ARPABET_MAP.get(base)
        if not sym:
            continue

        marker = ""
        if base in VOWELS and stress in ("1", "2"):
            if stress == "1":
                marker = "ˈ" if not primary_used else "ˌ"
                primary_used = True
            else:
                marker = "ˌ"

        if base == "AH" and stress in ("1", "2"):
            sym = "ʌ"
        if base == "ER" and stress in ("1", "2"):
            sym = "ɝ"

        parts.append(marker + sym)

    if not parts:
        return ""
    return "/" + "".join(parts) + "/"


def token_candidates(term):
    t = clean(term).lower()
    cands = [t]

    normalized = re.sub(r"[-_]+", " ", t)
    if normalized != t:
        cands.append(normalized)

    if " " not in t:
        if t.endswith("ies") and len(t) > 4:
            cands.append(t[:-3] + "y")
        if t.endswith("es") and len(t) > 4:
            cands.append(t[:-2])
        if t.endswith("s") and len(t) > 3:
            cands.append(t[:-1])
        if t.endswith("ed") and len(t) > 4:
            cands.append(t[:-2])
            cands.append(t[:-1])
        if t.endswith("ing") and len(t) > 5:
            cands.append(t[:-3])
            cands.append(t[:-3] + "e")

    parts = [p for p in re.split(r"[-\s]+", t) if p]
    if len(parts) > 1:
        cands.extend(parts)
        cands.append(parts[-1])
        cands.append(max(parts, key=len))

    out = []
    seen = set()
    for c in cands:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


dict_cache = {}
datamuse_cache = {}
wiki_cache = {}


def dict_ipa(term):
    if term in dict_cache:
        return dict_cache[term]
    out = ""
    try:
        data = get_json(
            "https://api.dictionaryapi.dev/api/v2/entries/en/"
            + urllib.parse.quote(term)
        )
        if isinstance(data, list):
            for entry in data:
                for p in entry.get("phonetics") or []:
                    txt = normalize_ipa_text(p.get("text", ""))
                    if txt:
                        out = txt
                        break
                if out:
                    break
            if not out:
                for entry in data:
                    txt = normalize_ipa_text(entry.get("phonetic", ""))
                    if txt:
                        out = txt
                        break
    except Exception:
        out = ""
    dict_cache[term] = out
    return out


def datamuse_pron(term):
    if term in datamuse_cache:
        return datamuse_cache[term]
    out = ""
    try:
        data = get_json(
            "https://api.datamuse.com/words?sp="
            + urllib.parse.quote(term)
            + "&md=pr&max=10"
        )
        if isinstance(data, list):
            ranked = sorted(
                data,
                key=lambda x: (
                    0 if x.get("word", "").lower() == term else 1,
                    -int(x.get("score", 0)),
                ),
            )
            for item in ranked:
                for tag in item.get("tags") or []:
                    if isinstance(tag, str) and tag.startswith("pron:"):
                        out = tag[5:].strip()
                        break
                if out:
                    break
    except Exception:
        out = ""
    datamuse_cache[term] = out
    return out


def best_ipa(term):
    for cand in token_candidates(term):
        ipa = dict_ipa(cand)
        if ipa:
            return ipa

    for cand in token_candidates(term):
        pron = datamuse_pron(cand)
        if pron:
            ipa = arpabet_to_ipa(pron)
            if ipa:
                return ipa

    parts = [p for p in re.split(r"[-\s]+", clean(term)) if p]
    if len(parts) > 1:
        ipa_parts = []
        for p in parts:
            one = ""
            for cand in token_candidates(p):
                one = dict_ipa(cand)
                if one:
                    break
            if not one:
                for cand in token_candidates(p):
                    pron = datamuse_pron(cand)
                    if pron:
                        one = arpabet_to_ipa(pron)
                        if one:
                            break
            if not one:
                return ""
            ipa_parts.append(one.strip("/[]"))
        return "/" + " ".join(ipa_parts) + "/"

    return ""


def wiki_thumbnail_for_title(title):
    key = clean(title).replace(" ", "_")
    if not key:
        return None
    cache_key = key.lower()
    if cache_key in wiki_cache:
        return wiki_cache[cache_key]

    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(key)
    try:
        data = get_json(url)
        src = (data.get("thumbnail") or {}).get("source")
        wiki_cache[cache_key] = src
        return src
    except Exception:
        wiki_cache[cache_key] = None
        return None


def image_candidates(term):
    cands = token_candidates(term)
    cands.extend([c.title() for c in cands if " " not in c])
    out = []
    seen = set()
    for c in cands:
        k = c.lower()
        if c and k not in seen:
            seen.add(k)
            out.append(c)
    return out


def choose_ext(final_url, content_type):
    path = PurePosixPath(urllib.parse.urlparse(final_url).path)
    suffix = "".join(path.suffixes).lower()
    if suffix.endswith(".jpg") or suffix.endswith(".jpeg"):
        return "jpg"
    if suffix.endswith(".png"):
        return "png"
    if suffix.endswith(".gif"):
        return "gif"
    if suffix.endswith(".svg"):
        return "svg"
    ct = (content_type or "").lower()
    if "png" in ct:
        return "png"
    if "gif" in ct:
        return "gif"
    if "svg" in ct:
        return "svg"
    return "jpg"


def make_fallback_svg(word, meaning):
    w, h = 1200, 700
    safe_word = html.escape(clean(word))
    snippet = html.escape(clean(meaning))
    if len(snippet) > 120:
        snippet = snippet[:117] + "..."
    hue = abs(hash(word)) % 360
    c1 = f"hsl({hue}, 72%, 88%)"
    c2 = f"hsl({(hue + 35) % 360}, 78%, 80%)"
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{c1}"/>
      <stop offset="100%" stop-color="{c2}"/>
    </linearGradient>
  </defs>
  <rect width="100%" height="100%" fill="url(#g)"/>
  <rect x="40" y="40" width="1120" height="620" rx="32" fill="rgba(255,255,255,0.72)"/>
  <text x="80" y="270" font-family="Avenir Next, Helvetica, Arial, sans-serif" font-size="96" font-weight="700" fill="#0f2a4a">{safe_word}</text>
  <text x="84" y="340" font-family="Avenir Next, Helvetica, Arial, sans-serif" font-size="34" fill="#1f4b7a">Memory image hint</text>
  <text x="84" y="410" font-family="Avenir Next, Helvetica, Arial, sans-serif" font-size="32" fill="#23415f">{snippet}</text>
</svg>'''
    return svg.encode("utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Fill IPA and ImageHint fields for EVP notes."
    )
    parser.add_argument("--model", default="English Vocabulary Pro")
    parser.add_argument("--deck", default="English Vocabulary Pro")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Refresh IPA and image for every note (default: only missing)",
    )
    parser.add_argument(
        "--wikipedia-delay",
        type=float,
        default=0.15,
        help="Delay between Wikipedia thumbnail calls in seconds",
    )
    args = parser.parse_args()

    version = invoke("version")
    ids = invoke("findNotes", query=f'deck:"{args.deck}" note:"{args.model}"')
    if not ids:
        print("No notes found.")
        return

    infos = []
    for start in range(0, len(ids), 250):
        infos.extend(invoke("notesInfo", notes=ids[start : start + 250]))

    targets = []
    for info in infos:
        fields = info.get("fields", {})
        word = clean(fields.get("Word", {}).get("value", ""))
        ipa = clean(fields.get("IPA", {}).get("value", ""))
        img = clean(fields.get("ImageHint", {}).get("value", ""))
        if not word:
            continue
        if args.all or not ipa or not img:
            targets.append(info)

    ipa_updated = 0
    img_updated = 0
    wiki_used = 0
    fallback_used = 0
    failed = []

    for info in targets:
        note_id = info["noteId"]
        fields = info.get("fields", {})
        word = clean(fields.get("Word", {}).get("value", ""))
        meaning = clean(fields.get("MeaningEnglish", {}).get("value", ""))
        old_ipa = clean(fields.get("IPA", {}).get("value", ""))
        old_img = clean(fields.get("ImageHint", {}).get("value", ""))

        update_fields = {}

        if args.all or not old_ipa:
            new_ipa = best_ipa(word)
            if new_ipa:
                update_fields["IPA"] = new_ipa
                ipa_updated += 1

        if args.all or not old_img:
            thumb_url = None
            for cand in image_candidates(word):
                thumb_url = wiki_thumbnail_for_title(cand)
                time.sleep(max(0.0, args.wikipedia_delay))
                if thumb_url:
                    break

            try:
                if thumb_url:
                    blob, final_url, ctype = get_bytes(thumb_url)
                    ext = choose_ext(final_url, ctype)
                    filename = f"evp_img_{sanitize(word)}_{note_id}.{ext}"
                    invoke(
                        "storeMediaFile",
                        filename=filename,
                        data=base64.b64encode(blob).decode("ascii"),
                    )
                    update_fields["ImageHint"] = f'<img src="{filename}">'
                    img_updated += 1
                    wiki_used += 1
                else:
                    blob = make_fallback_svg(word, meaning)
                    filename = f"evp_img_{sanitize(word)}_{note_id}.svg"
                    invoke(
                        "storeMediaFile",
                        filename=filename,
                        data=base64.b64encode(blob).decode("ascii"),
                    )
                    update_fields["ImageHint"] = f'<img src="{filename}">'
                    img_updated += 1
                    fallback_used += 1
            except Exception as e:
                failed.append(f"{word}: {e}")
                continue

        if update_fields:
            try:
                invoke(
                    "updateNoteFields", note={"id": note_id, "fields": update_fields}
                )
            except Exception as e:
                failed.append(f"{word}: {e}")

    # verify missing after update
    infos2 = []
    for start in range(0, len(ids), 250):
        infos2.extend(invoke("notesInfo", notes=ids[start : start + 250]))

    missing_ipa = 0
    missing_img = 0
    for info in infos2:
        f = info.get("fields", {})
        if not clean(f.get("IPA", {}).get("value", "")):
            missing_ipa += 1
        if not clean(f.get("ImageHint", {}).get("value", "")):
            missing_img += 1

    print(f"AnkiConnect v{version}")
    print(f"Total notes: {len(infos)}")
    print(f"Target notes: {len(targets)}")
    print(f"IPA updated: {ipa_updated}")
    print(f"ImageHint updated: {img_updated}")
    print(f"Wikipedia images used: {wiki_used}")
    print(f"Fallback SVG images used: {fallback_used}")
    print(f"Missing IPA after run: {missing_ipa}")
    print(f"Missing ImageHint after run: {missing_img}")
    print(f"Failures: {len(failed)}")
    if failed:
        for line in failed[:10]:
            print("-", line)


if __name__ == "__main__":
    main()
