# Rewind

**Rewind** is a lightweight, Git-inspired distributed version control system written in Python. Its goal is to provide the familiar Git workflow—repositories, staging, commits, branches, history, and recovery—through a simple `rewind` command-line interface.

> Rewind is currently under active development. The implemented commands are listed below; features marked as planned are roadmap items and are not yet available.

## Features

### Rewind object model

Rewind uses content-addressed objects similar to Git:

- **Blobs** store file contents.
- **Objects** are compressed and named with SHA-1 hashes.
- **The index** tracks files and blob hashes prepared for the next commit.
- **Ignore rules** use patterns from `.gitignore`.

### Planned Git-equivalent workflow

| Git workflow | Rewind goal |
|---|---|
| `git init` | `rewind init` |
| `git add` | `rewind add` |
| `git commit` | `rewind commit` |
| `git status` | `rewind status` |
| `git diff` | `rewind diff` |
| `git log` | `rewind log` |
| `git show` | `rewind show` |
| `git branch` | `rewind branch` |
| `git switch` / `git checkout` | `rewind switch` / `rewind checkout` |
| `git merge` | `rewind merge` |
| `git rebase` | `rewind rebase` |
| `git reset` | `rewind reset` |
| `git restore` | `rewind restore` |
| `git remote` | `rewind remote` |
| `git clone` | `rewind clone` |
| `git fetch` | `rewind fetch` |
| `git pull` | `rewind pull` |
| `git push` | `rewind push` |
| `git tag` | `rewind tag` |
| `git stash` | `rewind stash` |
| `git revert` | `rewind revert` |
| `git clean` | `rewind clean` |
| `git blame` | `rewind blame` |

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/) is recommended for project setup and execution

## Installation

Clone or download the project, enter it, and run it with Python:

```powershell
cd rewind
py .\src\rewind\main.py --help
```

To install the package and expose the `rewind` command:

```powershell
uv sync
uv run rewind --help
```

> Package script configuration is part of the project setup and may require the package entry point to match the module layout.

## Quick start

Initialize a repository:

```powershell
rewind init
```

This creates a hidden `.rewind` directory containing objects, refs, the index, and `HEAD`.

Stage a file:

```powershell
rewind add README.md
```

Stage every file in a directory:

```powershell
rewind add src
```

Stage multiple files or directories:

```powershell
rewind add README.md pyproject.toml src
```

Create a commit:

```powershell
rewind commit -m "Add initial implementation"
```

Specify an author:

```powershell
rewind commit -m "Fix startup behavior" --author "Ada Lovelace <ada@example.com>"
```

Commit messages and author names must not be empty.

## Command reference

### `rewind init`

Creates an empty Rewind repository in the current directory.

```powershell
rewind init
```

Running the command in an existing repository reports that it was reinitialized.

### `rewind add <path>...`

Stages files or directories for the next commit. Directory additions:

- recursively include regular files;
- skip `.rewind` metadata;
- skip files and directories matching patterns in `.gitignore`;
- store unchanged file contents as reused blob objects.

```powershell
rewind add index.py
rewind add src tests
rewind add .
```

### `rewind commit -m <message> [--author <author>]`

Creates a commit from the staged index. The default author is:

```text
Rewind User <user@rewind.com>
```

```powershell
rewind commit --message "Describe the change"
rewind commit -m "Describe the change" --author "Grace Hopper <grace@example.com>"
```

> Commit object creation is currently a placeholder and is planned for a subsequent release.

## Repository layout

```text
.rewind/
├── HEAD                 # References the current branch
├── index                # JSON file containing staged paths and object hashes
├── objects/             # Compressed, content-addressed objects
│   └── xx/              # SHA-1 prefix
└── refs/
    └── heads/           # Local branch references
```

The default branch is `main`.

## Ignoring files

Add ignore patterns to `.gitignore` at the repository root:

```gitignore
__pycache__/
*.pyc
.venv/
build/
dist/
.rewind/
```

Rewind currently supports basic exact-name, filename, and path matching patterns. The `.rewind` directory is always excluded.

## Development

Run the implementation directly during development:

```powershell
py .\src\rewind\main.py init
py .\src\rewind\main.py add <path>
py .\src\rewind\main.py commit -m "Your message"
```

## Current implementation status

- [x] Repository initialization
- [x] Hidden `.rewind` metadata directory
- [x] Content-addressed blob objects
- [x] SHA-1 object hashes
- [x] Zlib object compression
- [x] JSON staging index
- [x] Single-file staging
- [x] Recursive directory staging
- [x] Basic `.gitignore` handling
- [x] Commit command-line validation
- [ ] Commit and tree objects
- [ ] Branches and HEAD switching
- [ ] Status and diff
- [ ] Commit history and logs
- [ ] Merge and rebase
- [ ] Reset and restore
- [ ] Remotes and synchronization
- [ ] Tags and stash
- [ ] Configuration and aliases

## Contributing

Contributions are welcome. Add features through small, testable pull requests and preserve Git-like behavior wherever practical.

1. Fork the repository.
2. Create a feature branch.
3. Add tests for the behavior you implement.
4. Update this README and the command help text.
5. Open a pull request.

## License

Rewind is licensed under the **MIT License**. See [LICENSE](LICENSE) for the full license text.
