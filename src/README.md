# How the index is generated

`generate.py` scans a local clone of [mdn/content](https://github.com/mdn/content) and produces the complete `README.md` index.

## Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (or any Python runner — no external dependencies)
- A local clone of `mdn/content`

## Usage

```sh
# From the repository root:
uv run src/generate.py /path/to/mdn-content

# Custom output path:
uv run src/generate.py /path/to/mdn-content -o README.md

# Custom sections file:
uv run src/generate.py /path/to/mdn-content -s src/sections.json
```

## How it works

1. **Scan** — Walks every `index.md` under `files/en-us/` and extracts the `slug` and `title` from YAML front matter, plus a one-sentence description from the article body.

2. **Categorize** — Each article is matched to a section by its slug prefix (e.g. `Web/CSS/...` → CSS). Sections and their order are defined in `sections.json`.

3. **Organize** — Within each section, articles are grouped and formatted according to their structure:
   - **Subsectioned** — Sections with predefined subsections (CSS, JS, HTTP, etc.) split articles into named groups.
   - **Auto-grouped** — Large sections (200+ articles) like Web APIs are grouped by the next path level (interface name).
   - **Alphabetical** — The Glossary section groups terms A–Z.
   - **Flat** — Smaller sections list articles directly, grouped by topic.

4. **Output** — Writes a single Markdown file with a table of contents, section descriptions, and every article linked with its description.

## Files

| File | Purpose |
|------|---------|
| `generate.py` | Main script — article extraction, title cleaning, README generation |
| `sections.json` | Section definitions — labels, descriptions, subsection splits |

## Customizing sections

Edit `sections.json` to change section labels, descriptions, or subsection groupings. Each entry has:

```json
{
  "prefix": "Web/CSS",
  "label": "CSS",
  "description": "Section description shown in the README.",
  "subsections": {
    "Web/CSS/Reference/Properties": "Properties",
    "Web/CSS/Reference/Selectors": "Selectors"
  }
}
```

- **prefix** — Slug prefix used to match articles to this section
- **label** — Section heading in the README
- **description** — 2–3 sentence description shown below the heading
- **subsections** *(optional)* — Map of sub-prefixes to sub-heading labels; articles matching each sub-prefix are grouped under that heading
