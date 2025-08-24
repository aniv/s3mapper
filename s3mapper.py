#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path
from typing import Dict, List, Optional, Set

import yaml
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Header, Footer, Label, Static, Input, Button, DataTable, DirectoryTree, Markdown

class MapEntry:
    def __init__(self, typ: str, source: str, dest: str):
        assert typ in {"file", "glob"}
        self.typ = typ
        self.source = source
        self.dest = dest
    def to_yaml_obj(self):
        if self.typ == "file":
            return {"type": "file", "source": self.source, "dest_key": self.dest}
        else:
            return {"type": "glob", "source_glob": self.source, "dest_prefix": self.dest}

HELP_MD = """
# Keys
- Enter: add file with default mapping
- Space: toggle select
- e: edit destination
- p: set default prefix
- a: bulk assign
- r: remove mapping
- S: save YAML
- q: quit
"""

class StatusBar(Static):
    root: Path
    out_path: Path
    default_prefix = reactive("")
    selected_count = reactive(0)
    mapped_count = reactive(0)
    flash_message = reactive("")
    def __init__(self, root: Path, out_path: Path, default_prefix: str):
        super().__init__()
        self.root = root
        self.out_path = out_path
        self.default_prefix = default_prefix
    def render(self):
        base = f"Root: {self.root} | Out: {self.out_path} | Default prefix: '{self.default_prefix}' | Selected: {self.selected_count} | Mapped: {self.mapped_count}"
        if self.flash_message:
            return base + f" | {self.flash_message}"
        return base

class PrefixPrompt(Static):
    class Submitted(Message):
        def __init__(self, sender: "PrefixPrompt", value: str) -> None:
            self.value = value
            super().__init__()
    def compose(self) -> ComposeResult:
        yield Label("Enter destination prefix:")
        self.input = Input(placeholder="prefix/")
        yield self.input
        yield Horizontal(Button("OK", id="ok", variant="primary"), Button("Cancel", id="cancel"), classes="buttons")
    def on_mount(self):
        self.input.focus()
    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "ok":
            self.post_message(self.Submitted(self, self.input.value.strip()))
            self.remove()
        else:
            self.remove()
    def on_input_submitted(self, event: Input.Submitted):
        self.post_message(self.Submitted(self, event.value.strip()))
        self.remove()

class DestEditPrompt(Static):
    class Submitted(Message):
        def __init__(self, sender: "DestEditPrompt", value: str) -> None:
            self.value = value
            super().__init__()
    def __init__(self, initial: str):
        super().__init__()
        self.initial = initial
    def compose(self) -> ComposeResult:
        yield Label("Edit destination:")
        self.input = Input(value=self.initial)
        yield self.input
        yield Horizontal(Button("OK", id="ok", variant="primary"), Button("Cancel", id="cancel"), classes="buttons")
    def on_mount(self):
        self.input.focus()
        self.input.cursor_position = len(self.input.value)
    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "ok":
            self.post_message(self.Submitted(self, self.input.value.strip()))
            self.remove()
        else:
            self.remove()
    def on_input_submitted(self, event: Input.Submitted):
        self.post_message(self.Submitted(self, event.value.strip()))
        self.remove()

class MapperApp(App):
    CSS = """
    Screen { layout: vertical; }
    .main { height: 1fr; }
    DirectoryTree { width: 2fr; border: round #555; }
    DataTable { width: 3fr; border: round #555; }
    .side { padding: 1; }
    """
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("S", "save", "Save YAML"),
        Binding("e", "edit_dest", "Edit dest"),
        Binding("p", "set_prefix", "Set prefix"),
        Binding("a", "bulk_assign", "Bulk assign"),
        Binding("r", "remove_mapping", "Remove mapping"),
        Binding("space", "toggle_select", "Toggle select"),
        Binding("enter", "add_file", "Add file"),
        Binding("ctrl+enter", "add_file", "Add file"),
    ]
    def __init__(self, root: Path, out_path: Path, default_prefix: str):
        super().__init__()
        self.root = root
        self.out_path = out_path
        self.default_prefix = default_prefix
        self.selected_paths: Set[Path] = set()
        self.file_dest_overrides: Dict[Path, str] = {}
        self.dir_glob_prefix: Dict[Path, str] = {}
    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        self.status = StatusBar(self.root, self.out_path, self.default_prefix)
        yield self.status
        with Horizontal(classes="main"):
            self.dir_tree = DirectoryTree(str(self.root), id="dir_tree")
            yield self.dir_tree
            with Vertical(classes="side"):
                yield Label("Mappings (files & globs):")
                self.table = DataTable(id="table")
                self.table.add_columns("Type", "Source", "Destination")
                yield self.table
                yield Markdown(HELP_MD)
        yield Footer()
    def _rel(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except Exception:
            return str(path)
    def _default_dest_for_file(self, path: Path) -> str:
        rel = self._rel(path)
        prefix = self.default_prefix
        if prefix and not prefix.endswith("/"):
            prefix += "/"
        return prefix + rel.replace("\\", "/")
    def _rebuild_table(self):
        self.table.clear()
        for p, dest in sorted(self.file_dest_overrides.items(), key=lambda kv: str(kv[0])):
            self.table.add_row("file", str(p), dest)
        for d, destp in sorted(self.dir_glob_prefix.items(), key=lambda kv: str(kv[0])):
            self.table.add_row("glob", f"{d}/**", destp)
        self.status.mapped_count = len(self.file_dest_overrides) + len(self.dir_glob_prefix)
    def _current_tree_path(self) -> Optional[Path]:
        node = self.dir_tree.cursor_node
        if not node: return None
        try:
            return Path(node.data.path) if hasattr(node.data, "path") else Path(node.data)
        except Exception:
            return None
    def _flash(self, msg: str):
        self.status.flash_message = msg
        self.set_timer(2.0, lambda: setattr(self.status, "flash_message", ""))
    def action_toggle_select(self):
        p = self._current_tree_path()
        if p: self._toggle_select(p)
    def _toggle_select(self, path: Path):
        if path in self.selected_paths:
            self.selected_paths.remove(path)
        else:
            self.selected_paths.add(path)
        self.status.selected_count = len(self.selected_paths)
    def action_add_file(self):
        p = self._current_tree_path()
        if not p or p.is_dir():
            return
        if p not in self.file_dest_overrides:
            self.file_dest_overrides[p] = self._default_dest_for_file(p)
            self._rebuild_table()
            self._flash(f"Added {p.name}")
        else:
            self._flash("File already mapped (press 'e' to edit)")

    # Also handle the DirectoryTree event fired on Enter/double-click in Textual 5.x
    def on_directory_tree_file_selected(self, event: DirectoryTree.FileSelected):
        try:
            p = Path(event.path)
        except Exception:
            return
        if p not in self.file_dest_overrides:
            self.file_dest_overrides[p] = self._default_dest_for_file(p)
            self._rebuild_table()
            self._flash(f"Added {p.name}")
        else:
            self._flash("File already mapped (press 'e' to edit)")
        # Prevent default open action (optional)
        try:
            event.stop()
        except Exception:
            pass

    def action_edit_dest(self):
        p = self._current_tree_path()
        if not p: return
        if p.is_dir():
            initial = self.dir_glob_prefix.get(p, self.default_prefix)
        else:
            initial = self.file_dest_overrides.get(p, self._default_dest_for_file(p))
        self.mount(DestEditPrompt(initial))
    def action_set_prefix(self):
        self.mount(PrefixPrompt())
    def action_bulk_assign(self):
        self.mount(PrefixPrompt())
    def action_remove_mapping(self):
        p = self._current_tree_path()
        if not p: return
        if p.is_dir():
            self.dir_glob_prefix.pop(p, None)
        else:
            self.file_dest_overrides.pop(p, None)
        self._rebuild_table()
        self._flash(f"Removed mapping for {p.name}")
    def action_save(self):
        entries: List[MapEntry] = []
        for p, dest in self.file_dest_overrides.items():
            entries.append(MapEntry("file", str(p), dest))
        for d, destp in self.dir_glob_prefix.items():
            entries.append(MapEntry("glob", str(d / "**"), destp))
        doc = {"watch_root": str(self.root), "default_dest_prefix": self.default_prefix, "entries": [e.to_yaml_obj() for e in entries]}
        with open(self.out_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(doc, f, sort_keys=False)
        self.status.update(self.status.render())
        self._flash("YAML saved")
    def on_dest_edit_prompt_submitted(self, msg: DestEditPrompt.Submitted):
        p = self._current_tree_path()
        if not p: return
        val = msg.value
        if p.is_dir():
            if val and not val.endswith("/"): val += "/"
            self.dir_glob_prefix[p] = val
        else:
            self.file_dest_overrides[p] = val
        self._rebuild_table()
        self._flash(f"Updated {p.name}")
    def on_prefix_prompt_submitted(self, msg: PrefixPrompt.Submitted):
        val = msg.value
        if self.selected_paths:
            for p in list(self.selected_paths):
                if p.is_dir():
                    prefix = val if val.endswith("/") else val+"/"
                    self.dir_glob_prefix[p] = prefix
                else:
                    rel = self._rel(p).replace("\\", "/")
                    prefix = val if val.endswith("/") else val+"/"
                    self.file_dest_overrides[p] = prefix + rel
            self._rebuild_table()
            self._flash("Bulk assigned")
        else:
            self.default_prefix = val if val.endswith("/") else val+"/"
            self.status.default_prefix = self.default_prefix
            self._flash("Default prefix set")

def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--default-prefix", default="")
    return ap.parse_args()

def main():
    args = parse_args()
    root = Path(args.root).expanduser().resolve()
    out_path = Path(args.out).expanduser().resolve()
    app = MapperApp(root, out_path, args.default_prefix)
    app.run()

if __name__ == "__main__":
    main()
