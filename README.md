# S3 Mapper TUI

A terminal UI (built with [Textual](https://github.com/Textualize/textual)) to curate a YAML mapping file for selective S3 uploads.

- Browse a local directory tree
- Press **Enter** to add the current file to the mapping (or set a **glob rule** on a directory)
- Edit destination keys/prefixes
- Save a YAML manifest for your uploader

> Tested with Python 3.13 and `textual>=5`.

---

## Features

- **Tree navigation** over a chosen `--root` folder  
- **Quick add (Enter)**  
  - **File** → add mapping with default destination  
  - **Directory** → create/override a `glob` rule (`<dir>/**`)
- **Bulk assign**: apply a prefix to multiple selected items
- **Inline edits** with prompts
- **Status toasts** on add / update / remove / save

---

## Install (with `uv`)

```bash
# Create venv (Python 3.11+ recommended; 3.13 tested)
uv venv
source .venv/bin/activate

# Install deps
uv pip install textual pyyaml
```

*(Alternatively, see the `pyproject.toml` section below to install from project metadata.)*

---

## Run

```bash
uv run s3mapper.py --root /path/to/browse --out ./s3routes.yaml \
  --default-prefix clientA/uploads/
```

---

## Key Bindings

| Key | Action |
|---|---|
| ↑/↓/←/→, h/j/k/l | Navigate directory tree |
| **Enter** | Add mapping for current item (file or directory) |
| **Ctrl+Enter** | Add file mapping (fallback if Enter is captured by the tree) |
| **Space** | Toggle selection (for bulk assign) |
| **e** | Edit destination for current item |
| **p** | Set global default prefix |
| **a** | Bulk-assign selected items to a prefix |
| **r** | Remove mapping for current item |
| **S** | Save YAML |
| **q** | Quit |

> If your terminal swallows “Enter” in the tree, **Ctrl+Enter** is also bound to “Add file”. Double‑click on a file works too.

---

## YAML Schema

Example output (`--out s3routes.yaml`):

```yaml
watch_root: /abs/root
default_dest_prefix: clientA/uploads/
entries:
  - type: file
    source: /abs/root/docs/report.pdf
    dest_key: clientA/uploads/docs/report.pdf

  - type: glob
    source_glob: /abs/root/photos/**
    dest_prefix: media/raw/
```

- `type: file` → an explicit file mapping (`dest_key` is the full S3 object key)
- `type: glob` → a directory rule; keeps the relative path under `dest_prefix`

---

## Using the YAML in your uploader

```python
import fnmatch, yaml
from pathlib import Path

class Route:
    def __init__(self, typ, source, dest):
        self.typ = typ; self.source = source; self.dest = dest

    def matches(self, p: Path) -> bool:
        return (p == Path(self.source)) if self.typ == "file" else fnmatch.fnmatch(str(p), self.source)

    def key(self, p: Path) -> str:
        if self.typ == "file":
            return self.dest
        glob_root = self.source.replace("**", "")
        rel = str(p).replace(glob_root, "", 1).lstrip("/").replace("\\", "/")
        prefix = self.dest if self.dest.endswith("/") else self.dest + "/"
        return prefix + rel

doc = yaml.safe_load(open("s3routes.yaml"))
root = Path(doc["watch_root"])
routes = [Route("file", e["source"], e["dest_key"]) if e["type"]=="file"
          else Route("glob", e["source_glob"], e["dest_prefix"])
          for e in doc.get("entries", [])]
```

---

## Troubleshooting

- **Textual errors / API changes**  
  Stick to `textual>=5,<6`. If you pinned older Textual, remove incompatible kwargs like `show_root` on `DirectoryTree` and avoid assigning to `self.tree` (reserved on `App`).

- **Enter key doesn’t add**  
  Use **Ctrl+Enter**; or double-click; or press **e** to edit/add the mapping manually.

---

## Project Structure

```
s3mapper/
├─ s3mapper.py         # TUI app
├─ README.md
└─ pyproject.toml
```

---

Install from the project metadata:

```bash
uv pip install -e .
```

---

## Roadmap

- Optional: write presigned URLs alongside YAML  
- Import existing YAML and merge  
- “Dry run” exporter to preview S3 keys

---

## License

MIT
