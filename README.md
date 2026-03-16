# Anki Vocabulary Workspace

This folder stores the saved context, templates, and word batches for your
`English Vocabulary Pro` Anki note type.

## What is saved

- Session log from this setup: `logs/session-2026-03-16.md`
- Imported words batch: `data/words_batch_2026-03-16.txt`
- Current live templates exported from Anki:
  - `templates/front.html`
  - `templates/back.html`
  - `templates/styling.css`
  - `templates/model_snapshot.json`
- Utility scripts:
  - `scripts/export_current_model.py`
  - `scripts/update_model_from_templates.py`
  - `scripts/add_words_from_file.py`
  - `scripts/refresh_uk_audio.py`
  - `scripts/fill_ipa_and_images.py`

## Quick workflow next time

1. Pull/export latest live model from Anki:

```bash
python3 scripts/export_current_model.py
```

2. Edit files in `templates/`.

3. Push edited templates back into Anki:

```bash
python3 scripts/update_model_from_templates.py
```

4. Save new word batch in `data/` and ask to import/enrich it.

## Add more words later

1. Put one word/phrase per line in a file under `data/`, for example:

```bash
data/words_batch_YYYY-MM-DD.txt
```

2. Import definitions/examples into Anki:

```bash
python3 scripts/add_words_from_file.py --file data/words_batch_YYYY-MM-DD.txt
```

3. Generate UK audio for new words (missing `Audio` only):

```bash
python3 scripts/refresh_uk_audio.py
```

4. Fill missing IPA + images:

```bash
python3 scripts/fill_ipa_and_images.py
```

## Current model defaults

- Model: `English Vocabulary Pro`
- Deck: `English Vocabulary Pro`
- Template: `Meaning/Context -> Word (Single)`
- Audio preference: UK pronunciation (voice `Daniel` was generated)
