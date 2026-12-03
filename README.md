# Rewind

**Rewind** is a lightweight, Git-inspired version-control system written in Python. It provides a simple command-line workflow for repositories, staging, commits, branches, history, ignore rules, status checks, and cleanup.

## Features

- Blob, tree, and commit objects
- SHA-1 object hashes and zlib compression
- JSON staging index
- Recursive directory staging
- Commits with authors, timestamps, and parent links
- Local branches and `HEAD` switching
- Commit history and working-tree status
- `.rewindignore` patterns and language ignore templates
- Rich terminal output and optional debug logging
- Repository removal with dry-run, backup, and confirmation options

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/) (recommended)
- [Rich](https://rich.readtextthedocs.io/) (`rich>=15.0.0`)

## Installation

Install Rewind as an editable uv tool:

```powershell
git clone <repository-url>
cd rewind
uv tool install --editable . --reinstall
```

Verify the command:

```powershell
rewind --help
```

For a local project environment instead:

```powershell
uv sync
uv run rewind --help
```

During development, the source file can also be run directly:

```powershell
py .\src\rewind\main.py --help
```

## Quick start

Initialize a repository:

```powershell
rewind init
```

Initialize with ignore templates:

```powershell
rewind init --template python
rewind init -t python,javascript
rewind init --list-templates
```

Stage files or directories:

```powershell
rewind add README.md
rewind add src
rewind add README.md pyproject.toml src
rewind add .
```

Create a commit:

```powershell
rewind commit -m "Add initial implementation"
rewind commit -m "Fix startup behavior" --author "Ada Lovelace <ada@example.com>"
```

Review and navigate repository state:

```powershell
rewind status
rewind log
rewind log -n 5
rewind branch
rewind checkout -b feature
rewind checkout master
```

## Command reference

### `rewind init`

Creates `.rewind` in the current directory and initializes the `master` branch.

```powershell
rewind init
rewind init --template python
rewind init -t python,javascript,go
rewind init --list-templates
```

Available ignore templates include:

```text
python, java, kotlin, cpp, c, javascript, typescript, go,
rust, csharp, ruby, php, swift, dart
```

When a template is used, Rewind creates `.rewindignore` unless that file already exists. Existing ignore files are left untouched.

### `rewind add <path>...`

Stages one or more files or directories.

```powershell
rewind add index.py
rewind add src tests
rewind add README.md pyproject.toml src
rewind add .
```

Directory additions recurse through regular files, skip `.rewind`, and exclude files matching `.rewindignore`. Existing unchanged blobs are reused.

### `rewind commit -m <message> [--author <author>]`

Creates a tree and commit from the staged index, then updates the current branch.

```powershell
rewind commit --message "Describe the change"
rewind commit -m "Describe the change" --author "Grace Hopper <grace@example.com>"
```

The default author is `Rewind user <user@rewind.com>`. A commit is not created when nothing is staged or when the staged tree is unchanged.

### `rewind status`

Displays the current branch and repository changes:

- staged new files or modifications;
- unstaged modifications;
- deleted files;
- untracked files.

```powershell
rewind status
```

### `rewind log [-n <count>]`

Displays commit history from the current branch, newest first.

```powershell
rewind log
rewind log --max-count 10
rewind log -n 5
```

### `rewind branch [name] [-d]`

Lists branches, creates a branch at the current commit, or deletes a branch.

```powershell
rewind branch
rewind branch feature
rewind branch feature --delete
rewind branch feature -d
```

The current branch is marked with `*`.

### `rewind checkout <branch> [-b]`

Switches to an existing branch and restores its committed files.

```powershell
rewind checkout master
rewind checkout feature
rewind checkout -b feature
```

A new branch can only be created after at least one commit exists.

### `rewind deinit`

Removes Rewind version control while leaving working files untouched.

```powershell
rewind deinit
rewind deinit --dry-run
rewind deinit --backup
rewind deinit --backup --force
rewind deinit --keep-ignored
```

Available options:

| Option | Behavior |
|---|---|
| `--dry-run` | Shows the removal summary without deleting anything |
| `--force` | Skips the interactive confirmation prompt |
| `--backup` | Writes `.rewind-backup-<timestamp>.tar.gz` before removal |
| `--keep-ignored` | Preserves `.rewindignore`; otherwise, it is removed by default |

Without `--force`, the command requires the repository folder name followed by `yes` for confirmation.

## `.rewindignore`

Create `.rewindignore` in the repository root to exclude files and directories from `rewind add` and `rewind status`.

```gitignore
# Python
__pycache__/
*.py[cod]
.venv/
*.log

# Build output
build/
dist/

# Rewind metadata
.rewind/
```

Supported patterns include:

- exact names and filenames;
- filename globs such as `*.log`;
- path globs such as `build/*`;
- directory patterns such as `build/`;
- blank lines and comments beginning with `#`.

The `.rewind` directory is always excluded.

## Global options

Place `--debug` before the subcommand to enable internal logging:

```powershell
rewind --debug status
rewind --debug log
rewind --debug add src
```

## Repository layout

```text
.rewind/
├── HEAD                 # References the current branch
├── index                # JSON staged path-to-object map
├── objects/             # Zlib-compressed content-addressed objects
│   └── xx/              # Two-character SHA-1 prefix
└── refs/
    └── heads/           # Local branch references
```

The default branch is `master`.

## Object model

- **Blob:** stores file content.
- **Tree:** maps file names and directories to blob or subtree hashes.
- **Commit:** links a tree to parent commits and stores author, committer, timestamp, and message metadata.
- **Index:** records staged file paths and blob hashes.

## Development

```powershell
py .\src\rewind\main.py init
py .\src\rewind\main.py add <path>
py .\src\rewind\main.py commit -m "Your message"
py .\src\rewind\main.py status
py .\src\rewind\main.py log
```

## Implementation status

- [x] Repository initialization
- [x] Language ignore templates
- [x] `.rewindignore` matching
- [x] Blob, tree, and commit objects
- [x] SHA-1 object hashes
- [x] Zlib object compression
- [x] JSON staging index
- [x] Recursive directory staging
- [x] Commit creation and parent links
- [x] Branch listing, creation, deletion, and checkout
- [x] Working-tree restoration
- [x] Commit history
- [x] Working-tree status
- [x] Rich terminal output and debug logging
- [x] Repository deinitialization and backups
- [ ] Merge and rebase
- [ ] Remotes and synchronization
- [ ] Diff
- [ ] Tags and stash
- [ ] Configuration and aliases

## Contributing

Contributions are welcome. Preserve Git-like behavior where practical and keep changes small and testable.

1. Fork the repository.
2. Create a feature branch.
3. Add tests for the behavior you implement.
4. Update this README and command help text.
5. Open a pull request.

## License

Rewind is licensed under the **MIT License**. See [LICENSE](LICENSE) for the full license text.
