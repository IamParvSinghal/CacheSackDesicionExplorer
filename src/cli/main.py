"""CLI entrypoint for CacheSack Decision Explorer."""

from __future__ import annotations

import click

from .commands.analyze import analyze_cmd
from .commands.optimize import optimize_cmd
from .commands.explain import explain_cmd
from .commands.whatif import whatif_cmd


@click.group()
def main() -> None:
    """CacheSack Decision Explorer: admission decision explainability and what-if analysis."""
    pass


main.add_command(analyze_cmd, "analyze")
main.add_command(optimize_cmd, "optimize")
main.add_command(explain_cmd, "explain")
main.add_command(whatif_cmd, "whatif")


if __name__ == "__main__":
    main()
