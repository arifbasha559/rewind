from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import logging
import shutil
import sys
import time
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple  # noqa: UP035

from rich.console import Console
from rich.logging import RichHandler

console = Console()
logger = logging.getLogger("rewind")


def setup_logging(debug: bool) -> None:
    """Wire up rich-formatted logging. Debug mode shows internal trace messages."""
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[
            RichHandler(
                console=console,
                show_time=debug,
                show_path=False,
                markup=True,
                rich_tracebacks=debug,
            )
        ],
    )


IGNORE_TEMPLATES: Dict[str, List[str]] = {
    "python": [
        "__pycache__/",
        "*.py[cod]",
        "*$py.class",
        ".venv/",
        "venv/",
        "env/",
        "build/",
        "dist/",
        "*.egg-info/",
        ".eggs/",
        ".mypy_cache/",
        ".pytest_cache/",
        ".ruff_cache/",
        "*.log",
    ],
    "java": [
        "*.class",
        "*.jar",
        "*.war",
        "*.ear",
        "target/",
        ".gradle/",
        "build/",
        "out/",
        ".idea/",
        "*.iml",
    ],
    "kotlin": [
        "*.class",
        "build/",
        ".gradle/",
        "out/",
        ".idea/",
        "*.iml",
        "local.properties",
    ],
    "cpp": [
        "*.o",
        "*.obj",
        "*.exe",
        "*.out",
        "*.a",
        "*.so",
        "*.dylib",
        "*.dll",
        "build/",
        "cmake-build-*/",
        "CMakeFiles/",
        "CMakeCache.txt",
        "*.ilk",
        "*.pdb",
    ],
    "c": [
        "*.o",
        "*.obj",
        "*.exe",
        "*.out",
        "*.a",
        "*.so",
        "*.dylib",
        "build/",
        "*.gch",
    ],
    "javascript": [
        "node_modules/",
        "npm-debug.log*",
        "yarn-debug.log*",
        "yarn-error.log*",
        "dist/",
        "build/",
        ".next/",
        ".nuxt/",
        ".cache/",
        "coverage/",
        ".env",
        ".env.local",
    ],
    "typescript": [
        "node_modules/",
        "npm-debug.log*",
        "dist/",
        "build/",
        ".next/",
        ".cache/",
        "coverage/",
        "*.tsbuildinfo",
        ".env",
        ".env.local",
    ],
    "go": [
        "*.exe",
        "*.exe~",
        "*.dll",
        "*.so",
        "*.dylib",
        "*.test",
        "*.out",
        "bin/",
        "vendor/",
        "coverage.out",
    ],
    "rust": [
        "/target/",
        "**/*.rs.bk",
        "*.pdb",
    ],
    "csharp": [
        "bin/",
        "obj/",
        "*.user",
        "*.suo",
        ".vs/",
        "*.dll",
        "*.pdb",
        "packages/",
    ],
    "ruby": [
        "*.gem",
        ".bundle/",
        "vendor/bundle/",
        "log/",
        "tmp/",
        ".yardoc/",
        "_yardoc/",
        "coverage/",
    ],
    "php": [
        "vendor/",
        ".env",
        "*.log",
        "/.phpunit.cache/",
    ],
    "swift": [
        ".build/",
        "DerivedData/",
        ".swiftpm/",
        "*.xcodeproj/",
    ],
    "dart": [
        ".dart_tool/",
        ".packages",
        "build/",
        ".flutter-plugins",
        ".flutter-plugins-dependencies",
    ],
}


class RewindObject:
    def __init__(self, obj_type: str, content: bytes):
        self.type = obj_type
        self.content = content

    def hash(self) -> str:
        header = f"{self.type} {len(self.content)}\0".encode()
        return hashlib.sha1(header + self.content).hexdigest()

    def serialize(self) -> bytes:
        header = f"{self.type} {len(self.content)}\0".encode()
        return zlib.compress(header + self.content)

    @classmethod
    def deserialize(cls, data: bytes) -> RewindObject:
        decompressed = zlib.decompress(data)
        null_idx = decompressed.find(b"\0")
        header = decompressed[:null_idx].decode()
        content = decompressed[null_idx + 1 :]
        obj_type, _ = header.split(" ")
        return cls(obj_type, content)


class Blob(RewindObject):
    def __init__(self, content: bytes):
        super().__init__("blob", content)


class Tree(RewindObject):
    def __init__(self, entries: List[Tuple[str, str, str]] | None = None):
        self.entries = entries or []
        content = self._serialize_entries()
        super().__init__("tree", content)

    def _serialize_entries(self) -> bytes:
        content = b""
        for mode, name, obj_hash in sorted(self.entries):
            content += f"{mode} {name}\0".encode()
            content += bytes.fromhex(obj_hash)
        return content

    def add_entry(self, mode: str, name: str, obj_hash: str):
        self.entries.append((mode, name, obj_hash))
        self.content = self._serialize_entries()

    @classmethod
    def from_content(cls, content: bytes) -> Tree:
        tree = cls()
        i = 0
        while i < len(content):
            null_idx = content.find(b"\0", i)
            if null_idx == -1:
                break
            mode_name = content[i:null_idx].decode()
            mode, name = mode_name.split(" ", 1)
            obj_hash = content[null_idx + 1 : null_idx + 21].hex()
            tree.entries.append((mode, name, obj_hash))
            i = null_idx + 21
        return tree


class Commit(RewindObject):
    def __init__(
        self,
        tree_hash: str,
        parent_hashes: List[str],
        author: str,
        committer: str,
        message: str,
        timestamp: int | None = None,
    ):
        self.tree_hash = tree_hash
        self.parent_hashes = parent_hashes
        self.author = author
        self.committer = committer
        self.message = message
        self.timestamp = timestamp or int(time.time())
        content = self._serialize_commit()
        super().__init__("commit", content)

    def _serialize_commit(self):
        lines = [f"tree {self.tree_hash}"]
        for parent in self.parent_hashes:
            lines.append(f"parent {parent}")
        lines.append(f"author {self.author} {self.timestamp} +0000")
        lines.append(f"committer {self.committer} {self.timestamp} +0000")
        lines.append("")
        lines.append(self.message)
        return "\n".join(lines).encode()

    @classmethod
    def from_content(cls, content: bytes) -> Commit:
        lines = content.decode().split("\n")
        tree_hash = None
        parent_hashes = []
        author = None
        committer = None
        message_start = 0
        for i, line in enumerate(lines):
            if line.startswith("tree "):
                tree_hash = line[5:]
            elif line.startswith("parent "):
                parent_hashes.append(line[7:])
            elif line.startswith("author "):
                author_parts = line[7:].rsplit(" ", 2)
                author = author_parts[0]
                timestamp = int(author_parts[1])
            elif line.startswith("committer "):
                committer_parts = line[10:].rsplit(" ", 2)
                committer = committer_parts[0]
            elif line == "":
                message_start = i + 1
                break
        message = "\n".join(lines[message_start:])
        commit = cls(tree_hash, parent_hashes, author, committer, message, timestamp)  # type: ignore
        return commit


def resolve_templates(names: List[str]) -> Tuple[List[str], List[str]]:
    """Turns template names into .rewindignore lines. Returns (lines, unknown_names)."""
    lines: List[str] = []
    unknown: List[str] = []
    for raw_name in names:
        key = raw_name.strip().lower()
        if not key:
            continue
        if key not in IGNORE_TEMPLATES:
            unknown.append(raw_name.strip())
            continue
        lines.append(f"# --- {key} ---")
        lines.extend(IGNORE_TEMPLATES[key])
        lines.append("")
    return lines, unknown


class Repository:
    def __init__(self, path="."):
        self.path = Path(path).resolve()
        self.rewind_dir = self.path / ".rewind"
        self.objects_dir = self.rewind_dir / "objects"
        self.ref_dir = self.rewind_dir / "refs"
        self.heads_dir = self.ref_dir / "heads"
        self.head_file = self.rewind_dir / "HEAD"
        self.index_file = self.rewind_dir / "index"
        self.ignore_file = self.path / ".rewindignore"

    def init(self, template: str | None = None) -> bool:
        if self.rewind_dir.exists():
            return False

        logger.debug(f"Creating repository layout under [cyan]{self.rewind_dir}[/cyan]")

        self.rewind_dir.mkdir()
        self.objects_dir.mkdir()
        self.ref_dir.mkdir()
        self.heads_dir.mkdir()

        self.head_file.write_text("ref: refs/heads/master\n")
        logger.debug("Wrote HEAD -> refs/heads/master")

        self.save_index({})

        console.print(
            f"[green]\u2713[/green] Initialized empty Rewind repository in "
            f"[bold]{self.rewind_dir}[/bold]"
        )

        if template:
            names = template.split(",")
            pattern_lines, unknown = resolve_templates(names)

            if unknown:
                console.print(
                    f"[yellow]Unknown template(s): {', '.join(unknown)}[/yellow]. "
                    f"Available: {', '.join(sorted(IGNORE_TEMPLATES))}"
                )

            if pattern_lines:
                if self.ignore_file.exists():
                    console.print(
                        "[yellow]A .rewindignore already exists — left untouched. "
                        "Merge the template manually if you want it.[/yellow]"
                    )
                else:
                    self.ignore_file.write_text("\n".join(pattern_lines).strip() + "\n")
                    used = [
                        n.strip().lower()
                        for n in names
                        if n.strip().lower() in IGNORE_TEMPLATES
                    ]
                    console.print(
                        f"[green]\u2713[/green] Created .rewindignore from template(s): "
                        f"[bold]{', '.join(used)}[/bold]"
                    )

        return True

    def store_object(self, obj: RewindObject) -> str:
        obj_hash = obj.hash()
        obj_dir = self.objects_dir / obj_hash[:2]
        obj_file = obj_dir / obj_hash[2:]

        if not obj_file.exists():
            obj_dir.mkdir(exist_ok=True)
            obj_file.write_bytes(obj.serialize())
            logger.debug(f"Stored new {obj.type} object [yellow]{obj_hash}[/yellow]")
        else:
            logger.debug(
                f"{obj.type} object [yellow]{obj_hash}[/yellow] already exists, skipped write"
            )

        return obj_hash

    def load_index(self) -> Dict[str, str]:
        if not self.index_file.exists():
            return {}
        try:
            return json.loads(self.index_file.read_text())
        except Exception as e:
            logger.debug(f"Failed to parse index, treating as empty: {e}")
            return {}

    def save_index(self, index: Dict[str, str]):
        self.index_file.write_text(json.dumps(index, indent=2))
        logger.debug(
            f"Saved index with {len(index)} entr{'y' if len(index) == 1 else 'ies'}"
        )

    def load_ignore_patterns(self) -> List[str]:
        """Reads .rewindignore, skipping blank lines and # comments. Gitignore-style."""
        if not self.ignore_file.exists():
            logger.debug(f"No .rewindignore at [cyan]{self.ignore_file}[/cyan]")
            return []

        patterns = []
        for line in self.ignore_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                patterns.append(line)

        logger.debug(
            f"Loaded {len(patterns)} pattern(s) from [cyan]{self.ignore_file}[/cyan]: {patterns}"
        )
        return patterns

    def is_ignored(self, rel_path: str, patterns: List[str] | None = None) -> bool:
        """Checks a working-dir-relative path against .rewindignore patterns.

        Supports: plain globs against the full path or filename (*.log, build/*),
        and directory patterns (dist/ matches dist and everything under it).
        """
        if patterns is None:
            patterns = self.load_ignore_patterns()
        if not patterns:
            return False

        parts = Path(rel_path).parts
        filename = parts[-1]

        for pattern in patterns:
            if pattern.endswith("/"):
                dir_name = pattern.rstrip("/")
                if dir_name in parts[:-1] or dir_name == filename:
                    return True
                continue

            if fnmatch.fnmatch(rel_path, pattern) or fnmatch.fnmatch(filename, pattern):
                return True

        return False

    def add_file(self, path: str):
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"Path {path} not found")

        if self.is_ignored(path):
            console.print(
                f"[yellow]Skipped {path} — matches a .rewindignore pattern[/yellow]"
            )
            logger.debug(f"add_file: {path} matched .rewindignore, not staged")
            return

        content = full_path.read_bytes()
        blob = Blob(content)
        blob_hash = self.store_object(blob)
        index = self.load_index()
        index[path] = blob_hash
        self.save_index(index)
        console.print(f"[green]\u2713[/green] Added [bold]{path}[/bold]")

    def add_directory(self, path: str):
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"Directory {path} not found")
        if not full_path.is_dir():
            raise ValueError(f"{path} is not a directory")
        index = self.load_index()
        patterns = self.load_ignore_patterns()
        added_count = 0
        skipped_count = 0
        for file_path in full_path.rglob("*"):
            if file_path.is_file():
                if ".rewind" in file_path.parts:
                    continue
                rel_path = str(file_path.relative_to(self.path))
                if self.is_ignored(rel_path, patterns):
                    skipped_count += 1
                    continue
                content = file_path.read_bytes()
                blob = Blob(content)
                blob_hash = self.store_object(blob)
                index[rel_path] = blob_hash
                added_count += 1

        self.save_index(index)

        if added_count > 0:
            console.print(
                f"[green]\u2713[/green] Added {added_count} file"
                f"{'s' if added_count != 1 else ''} from [bold]{path}[/bold]"
            )
        else:
            console.print(f"[dim]Directory {path} already up to date[/dim]")

        if skipped_count > 0:
            console.print(
                f"[dim]Skipped {skipped_count} file{'s' if skipped_count != 1 else ''} "
                f"matching .rewindignore[/dim]"
            )
            logger.debug(
                f"add_directory: {skipped_count} file(s) excluded by .rewindignore"
            )

    def add_path(self, path: str) -> None:
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"Path {path} not found")
        if full_path.is_file():
            self.add_file(path)
        elif full_path.is_dir():
            self.add_directory(path)
        else:
            raise ValueError(f"{path} is neither a file nor a directory")

    def load_object(self, obj_hash: str) -> RewindObject:
        obj_dir = self.objects_dir / obj_hash[:2]
        obj_file = obj_dir / obj_hash[2:]
        if not obj_file.exists():
            raise FileNotFoundError(f"Object {obj_hash} not found")
        return RewindObject.deserialize(obj_file.read_bytes())

    def create_tree_from_index(self):
        index = self.load_index()
        if not index:
            tree = Tree()
            return self.store_object(tree)

        dirs = {}
        files = {}

        for file_path, blob_hash in index.items():
            parts = file_path.split("/")
            if len(parts) == 1:
                files[parts[0]] = blob_hash
            else:
                dir_name = parts[0]
                if dir_name not in dirs:
                    dirs[dir_name] = {}
                current = dirs[dir_name]
                for part in parts[1:-1]:
                    if part not in current:
                        current[part] = {}
                    current = current[part]
                current[parts[-1]] = blob_hash

        def create_tree_recursive(entries_dict: Dict):
            tree = Tree()
            for name, blob_hash in entries_dict.items():
                if isinstance(blob_hash, str):
                    tree.add_entry("100644", name, blob_hash)
                if isinstance(blob_hash, dict):
                    subtree_hash = create_tree_recursive(blob_hash)
                    tree.add_entry("40000", name, subtree_hash)
            return self.store_object(tree)

        root_entries = {**files}
        for dir_name, dir_contents in dirs.items():
            root_entries[dir_name] = dir_contents

        tree_hash = create_tree_recursive(root_entries)
        logger.debug(
            f"Built tree [yellow]{tree_hash}[/yellow] from {len(index)} index entries"
        )
        return tree_hash

    def get_current_branch(self) -> str:
        if not self.head_file.exists():
            return "master"
        head_content = self.head_file.read_text().strip()
        if head_content.startswith("ref: refs/heads/"):
            return head_content[16:]
        return "HEAD"

    def get_branch_commit(self, current_branch: str):
        branch_file = self.heads_dir / current_branch
        if branch_file.exists():
            return branch_file.read_text().strip()
        return None

    def set_branch_commit(self, current_branch: str, commit_hash: str):
        branch_file = self.heads_dir / current_branch
        branch_file.write_text(commit_hash + "\n")
        logger.debug(
            f"Branch [magenta]{current_branch}[/magenta] -> [yellow]{commit_hash}[/yellow]"
        )

    def commit(
        self,
        message: str,
        author: str = "Rewind User <user@rewind.com>",
    ):
        tree_hash = self.create_tree_from_index()
        current_branch = self.get_current_branch()
        parent_commit = self.get_branch_commit(current_branch)
        parent_hashes = [parent_commit] if parent_commit else []

        index = self.load_index()
        if not index:
            console.print("[yellow]nothing to commit, working tree clean[/yellow]")
            return None

        if parent_commit:
            parent_rewind_commit_obj = self.load_object(parent_commit)
            parent_commit_data = Commit.from_content(parent_rewind_commit_obj.content)
            if tree_hash == parent_commit_data.tree_hash:
                console.print("[yellow]nothing to commit, working tree clean[/yellow]")
                return None

        commit = Commit(
            tree_hash=tree_hash,
            parent_hashes=parent_hashes,
            author=author,
            committer=author,
            message=message,
        )
        commit_hash = self.store_object(commit)

        self.set_branch_commit(current_branch, commit_hash)
        self.save_index({})
        console.print(
            f"[green]\u2713[/green] [bold][{current_branch}][/bold] {commit_hash[:7]} {message}"
        )
        return commit_hash

    def get_files_from_tree_recursive(self, tree_hash: str, prefix: str = ""):
        files = set()
        try:
            tree_obj = self.load_object(tree_hash)
            tree = Tree.from_content(tree_obj.content)
            for mode, name, obj_hash in tree.entries:
                full_name = f"{prefix}{name}"
                if mode.startswith("100"):
                    files.add(full_name)
                elif mode.startswith("400"):
                    subtree_files = self.get_files_from_tree_recursive(
                        obj_hash, f"{full_name}/"
                    )
                    files.update(subtree_files)
        except Exception as e:
            logger.warning(f"Could not read tree {tree_hash}: {e}")
        return files

    def checkout(self, branch: str, create_branch: bool):
        previous_branch = self.get_current_branch()
        files_to_clear = set()
        previous_commit_hash = None
        try:
            previous_commit_hash = self.get_branch_commit(previous_branch)
            if previous_commit_hash:
                prev_commit_object = self.load_object(previous_commit_hash)
                prev_commit = Commit.from_content(prev_commit_object.content)
                if prev_commit.tree_hash:
                    files_to_clear = self.get_files_from_tree_recursive(
                        prev_commit.tree_hash
                    )
        except Exception:
            files_to_clear = set()

        branch_file = self.heads_dir / branch
        if not branch_file.exists():
            if create_branch:
                if previous_commit_hash:
                    self.set_branch_commit(branch, previous_commit_hash)
                    console.print(
                        f"[green]\u2713[/green] Created new branch [bold]{branch}[/bold]"
                    )
                else:
                    console.print(
                        "[red]\u2717[/red] No commits yet, cannot create a branch"
                    )
                    return
            else:
                console.print(
                    f"[red]\u2717[/red] Branch '[bold]{branch}[/bold]' not found."
                )
                console.print(
                    f"  Use [cyan]rewind checkout -b {branch}[/cyan] to create and switch to it."
                )
                return
        self.head_file.write_text(f"ref: refs/heads/{branch}\n")

        logger.debug(
            f"Clearing {len(files_to_clear)} file(s) from previous branch before restore"
        )

        self.restore_working_directory(branch, files_to_clear)
        console.print(f"[green]\u2713[/green] Switched to branch [bold]{branch}[/bold]")

    def restore_tree(self, tree_hash: str, path: Path):
        tree_obj = self.load_object(tree_hash)
        tree = Tree.from_content(tree_obj.content)
        for mode, name, obj_hash in tree.entries:
            file_path = path / name
            if mode.startswith("100"):
                blob_obj = self.load_object(obj_hash)
                blob = Blob(blob_obj.content)
                file_path.write_bytes(blob.content)
            elif mode.startswith("400"):
                file_path.mkdir(exist_ok=True)
                self.restore_tree(obj_hash, file_path)

    def restore_working_directory(self, branch: str, files_to_clear: set[str]):
        target_commit_hash = self.get_branch_commit(branch)
        if not target_commit_hash:
            return

        for rel_path in sorted(files_to_clear):
            file_path = self.path / rel_path
            try:
                if file_path.is_file():
                    file_path.unlink()
            except Exception as e:
                logger.debug(f"Could not remove {rel_path}: {e}")

        target_commit_obj = self.load_object(target_commit_hash)
        target_commit = Commit.from_content(target_commit_obj.content)

        if target_commit.tree_hash:
            self.restore_tree(target_commit.tree_hash, self.path)

        self.save_index({})

    def branch(self, branch_name: str, delete: bool = False):
        if delete and branch_name:
            branch_file = self.heads_dir / branch_name
            if branch_file.exists():
                branch_file.unlink()
                console.print(
                    f"[green]\u2713[/green] Deleted branch [bold]{branch_name}[/bold]"
                )
            else:
                console.print(f"[red]\u2717[/red] Branch {branch_name} not found")
            return

        current_branch = self.get_current_branch()
        if branch_name:
            current_commit = self.get_branch_commit(current_branch)
            if current_commit:
                self.set_branch_commit(branch_name, current_commit)
                console.print(
                    f"[green]\u2713[/green] Created branch [bold]{branch_name}[/bold]"
                )
            else:
                console.print(
                    "[red]\u2717[/red] No commits yet, cannot create a new branch"
                )
        else:
            branches = []
            for branch_file in self.heads_dir.iterdir():
                if branch_file.is_file() and not branch_file.name.startswith("."):
                    branches.append(branch_file.name)

            if not branches:
                console.print("[dim]No branches yet[/dim]")
                return

            for branch in sorted(branches):
                if branch == current_branch:
                    console.print(f"[green]* {branch}[/green]")
                else:
                    console.print(f"  {branch}")

    def _repo_stats(self):
        """Returns (unique_commit_count, branch_names, rewind_dir_size_bytes)."""
        branch_names = []
        if self.heads_dir.exists():
            branch_names = sorted(
                f.name
                for f in self.heads_dir.iterdir()
                if f.is_file() and not f.name.startswith(".")
            )

        seen_commits = set()
        for branch_name in branch_names:
            commit_hash = self.get_branch_commit(branch_name)
            while commit_hash and commit_hash not in seen_commits:
                seen_commits.add(commit_hash)
                try:
                    obj = self.load_object(commit_hash)
                    commit = Commit.from_content(obj.content)
                    commit_hash = (
                        commit.parent_hashes[0] if commit.parent_hashes else None
                    )
                except Exception:
                    break

        size_bytes = sum(
            f.stat().st_size for f in self.rewind_dir.rglob("*") if f.is_file()
        )
        return len(seen_commits), branch_names, size_bytes

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        size = float(size_bytes)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024:
                return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
            size /= 1024
        return f"{size:.1f}TB"

    def deinit(
        self,
        dry_run: bool = False,
        force: bool = False,
        backup: bool = False,
        keep_ignored: bool = False,
    ) -> bool:
        commit_count, branch_names, size_bytes = self._repo_stats()
        size_str = self._format_size(size_bytes)
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        backup_name = f".rewind-backup-{timestamp}.tar.gz"

        console.print("[bold]This will permanently delete:[/bold]")
        branch_summary = f" ({', '.join(branch_names)})" if branch_names else ""
        console.print(
            f"  {commit_count} commit{'s' if commit_count != 1 else ''} across "
            f"{len(branch_names)} branch{'es' if len(branch_names) != 1 else ''}{branch_summary}"
        )
        console.print(f"  .rewind directory ([bold]{size_str}[/bold])")
        if backup:
            console.print(f"  A backup will be written to [cyan]{backup_name}[/cyan]")
        has_ignore_file = self.ignore_file.exists()
        if has_ignore_file:
            if keep_ignored:
                console.print("  [cyan].rewindignore will be kept[/cyan]")
            else:
                console.print(
                    "  [bold].rewindignore[/bold] (pass --keep-ignored to preserve it)"
                )

        console.print("\n[green]Working files will NOT be touched.[/green]")

        if dry_run:
            console.print("\n[yellow]Dry run — nothing was deleted.[/yellow]")
            return True

        if not force:
            expected = self.path.name.lower()
            console.print(
                f"\n[yellow]WARNING: This is irreversible![/yellow] "
                f"To confirm, type the folder name [bold]{expected}[/bold]."
            )
            answer = input('>>>  ').strip().lower()
            if answer != expected:
                console.print("[yellow]Aborted — folder name didn't match. Nothing was deleted.[/yellow]")
                return False
            console.print("\n[yellow]WARNING: This will permanently delete the .rewind directory![/yellow]"
                          " Type [bold]'yes'[/bold] to confirm.")
            
            answer2 = input('>>>  ').strip().lower()
            if answer2 != "yes":
                console.print("[yellow]Aborted — confirmation not given. Nothing was deleted.[/yellow]")
                return False
        if backup:
            archive_path = shutil.make_archive(
                base_name=str(self.path / f".rewind-backup-{timestamp}"),
                format="gztar",
                root_dir=str(self.path),
                base_dir=".rewind",
            )
            logger.debug(f"Backup archive created at {archive_path}")
            console.print(
                f"[green]✓[/green] Backup written to [bold]{archive_path}[/bold]"
            )

        shutil.rmtree(self.rewind_dir)
        logger.debug(f"Removed {self.rewind_dir}")

        if has_ignore_file:
            if keep_ignored:
                logger.debug(".rewindignore preserved (--keep-ignored)")
            else:
                self.ignore_file.unlink()
                logger.debug("Removed .rewindignore")

        console.print(
            "[green]✓[/green] Rewind version control removed. Your working files are untouched."
        )
        return True

    def log(self, max_count: int = 10):
        current_branch = self.get_current_branch()
        commit_hash = self.get_branch_commit(current_branch)

        if not commit_hash:
            console.print("[dim]No commits yet![/dim]")
            return

        count = 0
        while commit_hash and count < max_count:
            commit_obj = self.load_object(commit_hash)
            commit = Commit.from_content(commit_obj.content)

            console.print(f"[yellow]commit {commit_hash}[/yellow]")
            console.print(f"Author: {commit.author}")
            console.print(f"Date:   {time.ctime(commit.timestamp)}")
            console.print(f"\n    {commit.message}\n")

            commit_hash = commit.parent_hashes[0] if commit.parent_hashes else None
            count += 1

    def build_index_from_tree(self, tree_hash: str, prefix: str = ""):
        index = {}
        try:
            tree_obj = self.load_object(tree_hash)
            tree = Tree.from_content(tree_obj.content)
            for mode, name, obj_hash in tree.entries:
                full_name = f"{prefix}{name}"
                if mode.startswith("100"):
                    index[full_name] = obj_hash
                elif mode.startswith("400"):
                    subindex = self.build_index_from_tree(obj_hash, f"{full_name}/")
                    index.update(subindex)
        except Exception as e:
            logger.warning(f"Could not read tree {tree_hash}: {e}")
        return index

    def get_all_files(self) -> List[Path]:
        files = []
        ignored_count = 0
        patterns = self.load_ignore_patterns()
        for item in self.path.rglob("*"):
            if ".rewind" in item.parts:
                continue
            if item.is_file():
                rel_path = str(item.relative_to(self.path))
                if self.is_ignored(rel_path, patterns):
                    ignored_count += 1
                    continue
                files.append(item)
        if patterns:
            logger.debug(
                f"get_all_files: {len(files)} tracked candidate(s), {ignored_count} excluded by .rewindignore"
            )
        return files

    def status(self):
        current_branch = self.get_current_branch()
        console.print(f"On branch [bold cyan]{current_branch}[/bold cyan]")
        index = self.load_index()
        current_commit_hash = self.get_branch_commit(current_branch)

        last_index_files = {}
        if current_commit_hash:
            try:
                commit_obj = self.load_object(current_commit_hash)
                commit = Commit.from_content(commit_obj.content)
                if commit.tree_hash:
                    last_index_files = self.build_index_from_tree(commit.tree_hash)
            except Exception as e:
                logger.debug(f"Could not load last commit tree: {e}")
                last_index_files = {}

        working_files = {}
        for item in self.get_all_files():
            rel_path = str(item.relative_to(self.path))
            try:
                content = item.read_bytes()
                blob = Blob(content)
                working_files[rel_path] = blob.hash()
            except Exception as e:
                logger.debug(f"Skipping unreadable file {rel_path}: {e}")
                continue

        staged_files = []
        unstaged_files = []
        untracked_files = []
        deleted_files = []

        for file_path in set(index.keys()) | set(last_index_files.keys()):
            index_hash = index.get(file_path)
            last_index_hash = last_index_files.get(file_path)
            if index_hash and not last_index_hash:
                staged_files.append(("new file", file_path))
            elif index_hash and last_index_hash and index_hash != last_index_hash:
                staged_files.append(("modified", file_path))

        if staged_files:
            console.print("\n[bold]Changes to be committed:[/bold]")
            for stage_status, file_path in sorted(staged_files):
                console.print(f"   [green]{stage_status}: {file_path}[/green]")

        for file_path in working_files:
            if file_path in index:
                if working_files[file_path] != index[file_path]:
                    unstaged_files.append(file_path)

        if unstaged_files:
            console.print("\n[bold]Changes not staged for commit:[/bold]")
            for file_path in sorted(unstaged_files):
                console.print(f"   [red]modified: {file_path}[/red]")

        for file_path in working_files:
            if file_path not in index and file_path not in last_index_files:
                untracked_files.append(file_path)

        if untracked_files:
            console.print("\n[bold]Untracked files:[/bold]")
            for file_path in sorted(untracked_files):
                console.print(f"   [yellow]{file_path}[/yellow]")

        for file_path in index:
            if file_path not in working_files:
                deleted_files.append(file_path)

        if deleted_files:
            console.print("\n[bold]Deleted files:[/bold]")
            for file_path in sorted(deleted_files):
                console.print(f"   [red]deleted: {file_path}[/red]")

        if (
            not staged_files
            and not unstaged_files
            and not deleted_files
            and not untracked_files
        ):
            console.print("\n[green]nothing to commit, working tree clean[/green]")


def main():
    parser = argparse.ArgumentParser(
        prog="rewind",
        description="Rewind - a tool for managing and reverting changes in your project.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show internal debug output (object hashing, index writes, tree building, etc.)",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    init_parser = subparsers.add_parser("init", help="Initialize a new repository")
    init_parser.add_argument(
        "-t",
        "--template",
        help="Comma-separated language template(s) for .rewindignore, e.g. python,javascript",
    )
    init_parser.add_argument(
        "--list-templates",
        action="store_true",
        help="List available ignore templates and exit",
    )

    add_parser = subparsers.add_parser(
        "add", help="Add files and directories to the staging area"
    )
    add_parser.add_argument("paths", nargs="+", help="Files and directories to add")

    commit_parser = subparsers.add_parser("commit", help="Create a new commit")
    commit_parser.add_argument("-m", "--message", help="Commit message", required=True)
    commit_parser.add_argument("--author", help="Author name and email")

    checkout_parser = subparsers.add_parser("checkout", help="Move/Create a new branch")
    checkout_parser.add_argument("branch", help="Branch to switch to")
    checkout_parser.add_argument(
        "-b",
        "--create-branch",
        action="store_true",
        help="Create and switch to a new branch",
    )

    branch_parser = subparsers.add_parser("branch", help="List or manage branches")
    branch_parser.add_argument("name", nargs="?")
    branch_parser.add_argument(
        "-d", "--delete", action="store_true", help="Delete the branch"
    )

    log_parser = subparsers.add_parser("log", help="Show commit history")
    log_parser.add_argument(
        "-n", "--max-count", type=int, default=10, help="Limit commits shown"
    )

    subparsers.add_parser("status", help="Show repository status")

    deinit_parser = subparsers.add_parser(
        "deinit", help="Remove version control, keeping working files"
    )
    deinit_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted, change nothing",
    )
    deinit_parser.add_argument(
        "--force", action="store_true", help="Skip the confirmation prompt"
    )
    deinit_parser.add_argument(
        "--backup",
        action="store_true",
        help="Archive .rewind to a .tar.gz before deleting",
    )
    deinit_parser.add_argument(
        "--keep-ignored",
        action="store_true",
        help="Preserve .rewindignore instead of deleting it",
    )

    args = parser.parse_args()
    setup_logging(args.debug)

    if not args.command:
        parser.print_help()
        return

    repo = Repository()
    not_a_repo_msg = (
        "[red]\u2717 Not a rewind repository.[/red] Run [cyan]rewind init[/cyan] first."
    )

    try:
        if args.command == "init":
            if args.list_templates:
                console.print("[bold]Available ignore templates:[/bold]")
                for key in sorted(IGNORE_TEMPLATES):
                    console.print(f"  {key}")
                return

            if not repo.init(template=args.template):
                console.print("[yellow]Repository already exists[/yellow]")
                return
        elif args.command == "add":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return
            for path in args.paths:
                repo.add_path(path)
        elif args.command == "commit":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return
            author = args.author or "Rewind user <user@rewind.com>"
            repo.commit(args.message, author)
        elif args.command == "checkout":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return
            repo.checkout(args.branch, args.create_branch)
        elif args.command == "branch":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return
            repo.branch(args.name, args.delete)
        elif args.command == "log":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return
            repo.log(args.max_count)
        elif args.command == "status":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return
            repo.status()
        elif args.command == "deinit":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return
            repo.deinit(
                dry_run=args.dry_run,
                force=args.force,
                backup=args.backup,
                keep_ignored=args.keep_ignored,
            )

    except Exception as e:
        logger.error(f"[red]Error:[/red] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
