import argparse
import sys

from .console import console, logger, setup_logging
from .ignore import IGNORE_TEMPLATES
from .repository import Repository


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

    remote_parser = subparsers.add_parser("remote", help="Manage remote repositories")
    remote_subparsers = remote_parser.add_subparsers(dest="remote_command")

    remote_add_parser = remote_subparsers.add_parser("add", help="Add a remote")
    remote_add_parser.add_argument("name", help="Remote name, e.g. origin")
    remote_add_parser.add_argument("path", help="Path to the other rewind repository")

    remote_remove_parser = remote_subparsers.add_parser(
        "remove", help="Remove a remote"
    )
    remote_remove_parser.add_argument("name", help="Remote name to remove")

    remote_subparsers.add_parser("list", help="List configured remotes")

    clone_parser = subparsers.add_parser("clone", help="Clone a rewind repository")
    clone_parser.add_argument("source", help="Path to the repository to clone")
    clone_parser.add_argument(
        "destination",
        nargs="?",
        help="Destination folder (defaults to the source's name)",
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
        elif args.command == "remote":
            if not repo.rewind_dir.exists():
                console.print(not_a_repo_msg)
                return

            if args.remote_command == "add":
                repo.add_remote(args.name, args.path)
            elif args.remote_command == "remove":
                repo.remove_remote(args.name)
            elif args.remote_command == "list" or not args.remote_command:
                repo.list_remotes()
        elif args.command == "clone":
            # Intentionally does not check repo.rewind_dir.exists() — clone is
            # expected to run where no rewind repository exists yet.
            repo.clone(args.source, args.destination)
    except Exception as e:  # noqa: BLE001
        logger.error(f"[red]Error:[/red] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
