# Rewind

[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Rewind is a lightweight, Git-inspired version-control system written in Python. It provides a small command-line workflow for local repositories, staging, commits, branches, ignore patterns, status checks, remotes, cloning, and repository cleanup.

## Why Rewind?

- Initialize repositories with a familiar CLI workflow.
- Stage individual files or entire directories recursively.
- Inspect staged, unstaged, deleted, and untracked changes.
- Create, switch, branch, and restore committed files.
- Apply language-specific ignore templates or custom `.rewindignore` patterns.
- Configure local remotes and clone another Rewind repository.
- Remove Rewind metadata with dry-run, backup, keep-ignore, and confirmation options.
- Use Rich terminal output and optional debug logging.

## Requirements

- Windows, macOS, or Linux
- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/) (recommended)
- Rich 15.0.0 or newer

## Installation

Clone this repository and install Rewind as an editable tool:

```powershell
git clone https://github.com/arifbasha559/rewind
cd rewind
uv tool install --editable . --reinstall
rewind --help
```

For a project-local environment:

```powershell
uv sync
uv run rewind --help
```

## Quick Start

Initialize a repository and optional ignore template:

```powershell
rewind init
rewind add README.md
rewind add src
rewind status
rewind commit -m "Add initial implementation"
rewind log
```

Initialize with one or more ignore templates:

```powershell
rewind init --template python
rewind init -t python,javascript
rewind init --list-templates
```

## Commands

| Command | Description |
|---|---|
| `rewind init` | Create a new `.rewind` repository. |
| `rewind init -t <templates>` | Initialize and create `.rewindignore` from comma-separated templates. |
| `rewind add <path>...` | Stage files or directories. |
| `rewind status` | Show staged, unstaged, deleted, and untracked files. |
| `rewind commit -m <message>` | Create a commit from the staged index. |
| `rewind log [-n <count>]` | Display commit history, newest first. |
| `rewind branch [name]` | List branches or create a branch. |
| `rewind branch <name> -d` | Delete a branch. |
| `rewind checkout <branch>` | Switch branches and restore their committed files. |
| `rewind checkout -b <branch>` | Create and switch to a branch. |
| `rewind remote add <name> <path>` | Configure a local remote. |
| `rewind remote remove <name>` | Remove a configured remote. |
| `rewind remote list` | List configured remotes. |
| `rewind clone <source> [destination]` | Clone a local Rewind repository. |
| `rewind deinit` | Remove Rewind metadata while keeping working files. |

## Branches and History

```powershell
rewind branch
rewind branch feature
rewind checkout feature
rewind checkout -b experiment
rewind log -n 20
```

The default branch is `main`. Rewind restores committed files when switching branches.

## Ignore Files

Create `.rewindignore` in the repository root to exclude files and directories:

```gitignore
__pycache__/
*.py[cod]
.venv/
build/
dist/
*.log
.rewind/
.git/
```

Blank lines and lines beginning with `#` are ignored. Patterns support file globs, filename matches, and directory patterns. `.rewind`, `.git`, `.venv`, `venv`, and `env` are always protected internally.

Available template names:

```text
python, java, kotlin, cpp, c, javascript, typescript, go,
rust, csharp, ruby, php, swift, dart
```

## Remotes and Local Cloning

Rewind remotes are local filesystem paths:

```powershell
rewind remote add origin C:\Projects\rewind-source
rewind remote list
rewind remote remove origin
```

Clone a local Rewind repository:

```powershell
rewind clone C:\Projects\rewind-source
rewind clone C:\Projects\rewind-source C:\Projects\rewind-copy
```

Cloning copies repository objects and branch references, restores the source `HEAD` branch, and adds the source as `origin`.

## Debug Output

Place `--debug` before the subcommand:

```powershell
rewind --debug status
rewind --debug add src
rewind --debug log
```

## Remove Rewind

Preview removal or create a backup before deleting `.rewind`:

```powershell
rewind deinit --dry-run
rewind deinit --backup
rewind deinit --backup --force
rewind deinit --keep-ignored
```

`rewind deinit` does not delete working files. Without `--force`, it asks for confirmation. `--keep-ignored` preserves `.rewindignore`; otherwise, `.rewindignore` is removed by default. Backups are written as `.rewind-backup-<timestamp>.tar.gz` in the repository directory.

## Repository Layout

```text
.rewind/
├── HEAD                 # Current branch reference
├── config               # JSON configuration, including remotes
├── index                # JSON staging index
├── objects/             # Blobs, trees, and commits
└── refs/
    └── heads/           # Local branch references
```

Rewind stores blobs for file content, trees for directory structure, and commits for snapshots and history.

## Project Structure

```text
src/rewind/
├── cli.py          # Command-line argument handling
├── console.py      # Console and logging setup
├── ignore.py       # Ignore templates and template resolution
├── objects.py      # Repository object types
├── repository.py   # Repository operations and working-tree logic
└── __init__.py     # Package entry point
```

## Development

Create the environment and run the test suite:

```powershell
uv sync
uv run python -m unittest discover -s tests -v
```

Run the CLI through the package entry point:

```powershell
uv run rewind --help
uv run rewind status
uv run rewind commit -m "Your message"
```

Merge and rebase operations are not currently implemented.

## Getting Help

- Run `rewind --help` or `rewind <command> --help` for CLI usage.
- Review this README and the source under `src/rewind/`.
- Open an issue in the project repository for bugs or feature requests.

## Maintainer and Contributions

Rewind is maintained by **Arifbasha** (`arifbasha559@gmail.com`).

Contributions are welcome. Open an issue to discuss a proposed change, keep pull requests focused, add or update tests for changed behavior, and verify the relevant CLI commands locally.

## License

Rewind is available under the [MIT License](LICENSE).
