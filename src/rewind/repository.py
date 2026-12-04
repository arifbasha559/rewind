import fnmatch
import json
import shutil
import time
from pathlib import Path
from typing import Dict, List  # noqa: UP035

from .console import console, logger
from .ignore import IGNORE_TEMPLATES, resolve_templates
from .objects import Blob, Commit, RewindObject, Tree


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

        self.head_file.write_text("ref: refs/heads/main\n")
        logger.debug("Wrote HEAD -> refs/heads/main")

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

    def load_index(self) -> Dict[str, str]:  # noqa: UP006
        if not self.index_file.exists():
            return {}
        try:
            return json.loads(self.index_file.read_text())
        except Exception as e:  # noqa: BLE001
            logger.debug(f"Failed to parse index, treating as empty: {e}")
            return {}

    def save_index(self, index: Dict[str, str]):  # noqa: UP006
        self.index_file.write_text(json.dumps(index, indent=2))
        logger.debug(
            f"Saved index with {len(index)} entr{'y' if len(index) == 1 else 'ies'}"
        )

    def load_ignore_patterns(self) -> List[str]:  # noqa: UP006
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

    def is_ignored(self, rel_path: str, patterns: List[str] | None = None) -> bool:  # noqa: UP006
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

        def create_tree_recursive(entries_dict: Dict):  # noqa: UP006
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
            return "main"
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
        except Exception as e:  # noqa: BLE001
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
        except Exception:  # noqa: BLE001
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
            except Exception as e:  # noqa: BLE001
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
                except Exception:  # noqa: BLE001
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
            answer = input(">>>  ").strip().lower()
            if answer != expected:
                console.print(
                    "[yellow]Aborted — folder name didn't match. Nothing was deleted.[/yellow]"
                )
                return False
            console.print(
                "\n[yellow]WARNING: This will permanently delete the .rewind directory![/yellow]"
                " Type [bold]'yes'[/bold] to confirm."
            )

            answer2 = input(">>>  ").strip().lower()
            if answer2 != "yes":
                console.print(
                    "[yellow]Aborted — confirmation not given. Nothing was deleted.[/yellow]"
                )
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
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not read tree {tree_hash}: {e}")
        return index

    def get_all_files(self) -> List[Path]:  # noqa: UP006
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
            except Exception as e:  # noqa: BLE001
                logger.debug(f"Could not load last commit tree: {e}")
                last_index_files = {}

        working_files = {}
        for item in self.get_all_files():
            rel_path = str(item.relative_to(self.path))
            try:
                content = item.read_bytes()
                blob = Blob(content)
                working_files[rel_path] = blob.hash()
            except Exception as e:  # noqa: BLE001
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

        for file_path in working_files:  # noqa: PLC0206
            if file_path in index:  # noqa: SIM102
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
