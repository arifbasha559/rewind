import logging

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
