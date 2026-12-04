# Rewind

[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Rewind is a lightweight, Git-inspired version-control system written in Python. It provides a small command-line workflow for repositories, staging, commits, branches, history, ignore patterns, status checks, and repository cleanup.

## Why Rewind?

- Initialize and manage local repositories with familiar commands.
- Store compressed, SHA-1-addressed blob, tree, and commit objects.
- Stage individual files or entire directories recursively.
- Apply language ignore templates and custom `.rewindignore` patterns.
- Inspect staged, unstaged, deleted, and untracked changes.
- Create, switch, and delete local branches.
- Restore committed files when switching branches.
- Remove Rewind metadata with dry-run, backup, and confirmation options.
- Display Rich terminal output and optional debug logging.

## Requirements

- Windows, macOS, or Linux
- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/) (recommended)
- Rich 15.0.0 or newer

## Installation

Clone the repository and install Rewind as an editable tool:

```powershell
git clone https://github.com/arifbasha559/rewind
cd rewind
uv tool install --editable . --reinstall
rewind --help
```

Alternatively, create a local project environment:

```powershell
uv sync
uv run rewind --help
```

## Quick Start

Initialize a repository and optional ignore template:

```powershell
rewind init
rewind init --template python
rewind init -t python,javascript
rewind init --list-templates
```

Stage, inspect, and commit changes:

```powershell
rewind add README.md
rewind add src
rewind add .
rewind status
rewind commit -m "Add initial implementation"
rewind log
```

Create and switch branches:

```powershell
rewind branch
rewind branch feature
rewind checkout feature
rewind checkout -b experiment
```

## Commands

| Command | Description |
|---|---|
| `rewind init` | Create a new `.rewind` repository. |
| `rewind add <path>...` | Stage files or directories. |
| `rewind commit -m <message>` | Create a commit from the staged index. |
| `rewind status` | Show staged, unstaged, deleted, and untracked files. |
| `rewind log [-n <count>]` | Display commit history, newest first. |
| `rewind branch [name]` | List branches or create a branch. |
| `rewind branch <name> -d` | Delete a branch. |
| `rewind checkout <branch>` | Switch branches and restore committed files. |
| `rewind checkout -b <branch>` | Create and switch to a branch. |
| `rewind deinit` | Remove Rewind metadata while keeping working files. |

### Ignore Files

Create `.rewindignore` in the repository root to exclude files and directories:

```gitignore
__pycache__/
*.py[cod]
.venv/
build/
dist/
*.log
.rewind/
```

The following initialization templates are available:

```text
python, java, kotlin, cpp, c, javascript, typescript, go,
rust, csharp, ruby, php, swift, dart
```

### Debug Output

Place `--debug` before the subcommand:

```powershell
rewind --debug status
rewind --debug add src
rewind --debug log
```

### Remove Rewind

Preview removal or create a backup before deleting `.rewind`:

```powershell
rewind deinit --dry-run
rewind deinit --backup
rewind deinit --backup --force
rewind deinit --keep-ignored
```

`rewind deinit` does not delete working files. Without `--force`, it asks for confirmation. `--keep-ignored` preserves `.rewindignore`; otherwise, the ignore file is removed by default.

## Repository Layout

```text
.rewind/
├── HEAD                 # Current branch reference
├── index                # JSON staging index
├── objects/             # Zlib-compressed, SHA-1-addressed objects
└── refs/
    └── heads/           # Local branch references
```

The default branch is `main`. Rewind stores blobs for file content, trees for directory structure, and commits for snapshots and history.

## Project Structure

```text
src/rewind/
├── cli.py          # Command-line argument handling
├── console.py      # Rich console and logging setup
├── ignore.py       # Ignore templates and template resolution
├── objects.py      # Blob, tree, commit, and object serialization
├── repository.py   # Repository operations and working-tree logic
└── __init__.py     # Package entry point
```

## Development

Run the CLI through the package entry point:

```powershell
uv run rewind --help
uv run rewind status
uv run rewind commit -m "Your message"
```

Merge and rebase operations are not currently implemented.

## Getting Help

- Run `rewind --help` or `rewind <command> --help` for CLI usage.
- Review this README and the project source under `src/rewind/`.
- Open an issue in the project repository for bugs or feature requests.

## Maintainer and Contributions

Rewind is maintained by **Arifbasha** (`arifbasha559@gmail.com`).

Contributions are welcome. Open an issue to discuss a change before submitting a pull request, keep changes focused, and test commands that you modify or add.

## License

Rewind is available under the [MIT License](LICENSE).
