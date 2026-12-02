from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import sys
import zlib
from pathlib import Path
from typing import Dict  # noqa: UP035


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
        decompressed_data = zlib.decompress(data)
        null_idx = decompressed_data.index(b"\0")
        header = decompressed_data[:null_idx].decode()
        content = decompressed_data[null_idx + 1 :]
        obj_type, _size = header.split(" ")
        return cls(obj_type, content)


class Blob(RewindObject):
    def __init__(self, content: bytes):
        super().__init__("blob", content)

    def get_content(self) -> bytes:
        return self.content


class Tree(RewindObject):
    def __init__(self, entries: list[tuple[str, str, str]] | None = None):
        self.entries = entries or []
        super().__init__("tree", self.entries)

    def _serialize(self) -> bytes:
        serialized_entries = b""
        for mode, name, obj_hash in sorted(self.entries):
            serialized_entries += f"{mode} {name}\0".encode() + bytes.fromhex(obj_hash)
        return serialized_entries

    def add_entry(self, mode: str, name: str, obj_hash: str) -> None:
        self.entries.append((mode, name, obj_hash))
        self.content = self._serialize()

    @classmethod
    def from_content(cls, content: bytes) -> Tree:
        tree = cls()
        idx = 0
        while idx < len(content):
            null_idx = content.index(b"\0", idx)
            if null_idx == -1:
                break
            entry = content[idx:null_idx].decode()
            mode, name = entry.split(" ", 1)
            obj_hash = content[null_idx + 1 : null_idx + 21].hex()
            tree.entries.append((mode, name, obj_hash))
            idx = null_idx + 21
        return tree


class Repository:
    def __init__(self, path: str = "."):
        self.path = Path(path).resolve()
        self.repo_path = self.path / ".rewind"
        # .rewind/objects
        self.objects_dir = self.repo_path / "objects"
        # .rewind/refs
        self.refs_dir = self.repo_path / "refs"
        # .refs/heads
        self.heads_dir = self.refs_dir / "heads"
        # .rewind/HEAD
        self.head_file = self.repo_path / "HEAD"
        # .rewind/index
        self.index_file = self.repo_path / "index"

    def init(self) -> bool:
        if self.repo_path.exists():
            return False  # Repository already exists

        # create the necessary directories and files for the repository
        self.repo_path.mkdir(parents=True)
        self.objects_dir.mkdir(parents=True)
        self.refs_dir.mkdir(parents=True)
        self.heads_dir.mkdir(parents=True)
        if os.name == "nt":
            self.FILE_ATTRIBUTE_HIDDEN = 0x02
            ctypes.windll.kernel32.SetFileAttributesW(
                str(self.repo_path), self.FILE_ATTRIBUTE_HIDDEN
            )
        self.save_index({})  # Initialize index with an empty dictionary
        # Initialize HEAD and index with default values
        self.head_file.write_text("ref: refs/heads/main\n")

        return True

    def store_object(self, obj: RewindObject) -> str:
        obj_hash = obj.hash()
        obj_dir = self.objects_dir / obj_hash[:2]
        obj_file = obj_dir / obj_hash[2:]

        if not obj_file.exists():
            obj_dir.mkdir(parents=True, exist_ok=True)
            obj_file.write_bytes(obj.serialize())
        return obj_hash

    def load_index(self) -> Dict[str, str]:
        if not self.index_file.exists():
            return {}
        try:
            return json.loads(self.index_file.read_text())
        except json.JSONDecodeError:
            print(f"Error: Failed to parse index file at {self.index_file}")
            return {}

    def save_index(self, index: Dict[str, str]) -> None:
        self.index_file.write_text(json.dumps(index, indent=2))

    def add_file(self, path: str) -> None:
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"fatal: pathspec '{path}' did not match any files")
        # Read the file content and store it in the objects directory
        content = full_path.read_bytes()
        # create a Blob object and serialize it
        blob = Blob(content)
        # store the serialized blob in the objects directory and get its hash
        blob_hash = self.store_object(blob)
        # Load the current index, update it with the new file and its hash, and save it back
        index = self.load_index()
        index[path] = blob_hash
        self.save_index(index)
        print(f"Added {path}")

    def load_ignore_patterns(self, gitignore_path: Path) -> list[str]:
        if not gitignore_path.exists():
            return []

        patterns: list[str] = []
        for raw_line in gitignore_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            patterns.append(line.rstrip("/"))
        return patterns

    def is_ignored(self, file_path: Path, root_path: Path, patterns: list[str]) -> bool:
        rel_path = file_path.relative_to(root_path)

        # Always ignore internal VCS metadata
        if ".rewind" in rel_path.parts:
            return True

        for pattern in patterns:
            # Match against the relative path, any parent folder name, or the file name
            if (
                rel_path.match(pattern)
                or file_path.match(pattern)
                or any(part == pattern for part in rel_path.parts)
            ):
                return True

        return False

    def add_directory(self, path: str) -> None:
        # Recursively add all files in the directory to the index
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"fatal: pathspec '{path}' did not match any files")
        if not full_path.is_dir():
            raise ValueError(f"Path '{path}' is not a directory")
        index = self.load_index()
        added_files = []
        patterns = self.load_ignore_patterns(self.path / ".gitignore")
        for file_path in full_path.rglob(
            "*"
        ):  # Recursively find all files and directories
            if file_path.is_file():
                if self.is_ignored(file_path, self.path, patterns):
                    # print(f"Skipping {file_path} due to ignore rules")
                    continue
                if ".rewind" in file_path.parts:
                    continue  # Skip files in the .rewind directory
                # absolute path to relative path
                relative_path = str(file_path.relative_to(self.path))
                content = file_path.read_bytes()
                blob = Blob(content)
                blob_hash = self.store_object(blob)
                index[relative_path] = blob_hash
                added_files.append(relative_path)
        if added_files:
            print(f"Added files: {', '.join(added_files)}")
            print(f"Added {len(added_files)} files from directory '{path}'")
        else:
            print(f"No files found in directory '{path}' to add.")

        self.save_index(index)

    def add_path(self, path: str) -> None:
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"fatal: pathspec '{path}' did not match any files")
        if full_path.is_file():
            self.add_file(path)
        elif full_path.is_dir():
            self.add_directory(path)
        else:
            raise ValueError(f"Invalid path: {path}")

    def create_tree_from_index(self):
        index = self.load_index()
        if not index:
            tree = Tree()
            return self.store_object(tree)
        dirs = {}
        files = {}
        for file_path, obj_hash in index.items():
            parts = file_path.split(os.sep)
            if len(parts) == 1:
                files[parts[0]] = obj_hash
            else:
                dir_name = parts[0]
                sub_path = os.sep.join(parts[1:])
                if dir_name not in dirs:
                    dirs[dir_name] = {}
                current = dirs[dir_name]
                for part in parts[1:-1]:
                    if part not in current:
                        current[part] = {}
                    current = current[part]

        def create_tree_recursively(entries):
            tree = Tree()
            for name, blob_hash in entries.items():
                if isinstance(blob_hash, str):
                    tree.add_entry("100644", name, blob_hash)
                else:
                    subtree_hash = create_tree_recursively(blob_hash)
                    tree.add_entry("40000", name, subtree_hash)
            return self.store_object(tree)

        root_entries = {**files}
        for dir_name, dir_content in dirs.items():
            root_entries[dir_name] = dir_content

    def commit(self, message: str, author: str):
        tree_hash = self.create_tree_from_index()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rewind is a tool for managing and reverting changes in your project."
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # subparsers for each command
    init_parser = subparsers.add_parser("init", help="initialize a new repo")
    add_parser = subparsers.add_parser("add", help="add files to the repo")
    commit_parser = subparsers.add_parser("commit", help="commit changes to the repo")

    # argument for the add command
    add_parser.add_argument("paths", nargs="+", help="files to add to the repo")

    # argument for the commit command
    commit_parser.add_argument("-m", "--message", required=True, help="commit message")
    commit_parser.add_argument("-author", "--author", help="author of the commit")

    # parse the arguments
    arg = parser.parse_args()

    # handle commands
    if not arg.command:
        parser.print_help()
        return
    repo = Repository(".")

    try:
        if arg.command == "init":
            if not repo.init():
                print(
                    f"Reinitialized existing Git repository in {Path('.').cwd()}/.rewind"
                )
                return
            print(f"Initialized empty Git repository in {Path('.').cwd()}/.rewind")

        elif arg.command == "add":
            if not repo.repo_path.exists():
                print(
                    "Please initialize the repository first using 'rewind init' before adding files."
                )
                return
            for path in arg.paths:
                repo.add_path(path)

        elif arg.command == "commit":
            if not arg.message.strip():
                print("Error: commit message is required")
                sys.exit(1)
            author = arg.author if arg.author else "Rewind User <user@rewind.com>"
            if author:
                print(f"Committing as {author}")

            repo.commit(arg.message, author)

        # Exception handling for argument parsing and file operations
    except argparse.ArgumentError as argErr:
        print(f"Error: {argErr}")
        sys.exit(1)
    except FileNotFoundError as fnfErr:
        print(f"File not found: {fnfErr}")
        sys.exit(1)
    except Exception as e:  # noqa: BLE001
        print(f"An unexpected error occurred: {e}")
        sys.exit(1)


main()
