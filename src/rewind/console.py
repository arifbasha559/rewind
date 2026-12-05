import logging

from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

console = Console()
logger = logging.getLogger("rewind")
table = Table(title="Files added to the index", show_header=True)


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
