"""Command-line interface for mlip-fuzz."""

from __future__ import annotations

import argparse
from pathlib import Path
from rich.console import Console
from rich.table import Table

from mlip_fuzz.calculators import list_models
from mlip_fuzz.runner import ALL_ORACLES, run_audit
from mlip_fuzz.scorecard import merge_reports

console = Console()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mlip-fuzz",
        description="Deterministic metamorphic & differential fuzzer for uMLIPs.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-models", help="Show registered reference and uMLIP calculators.")

    p_audit = sub.add_parser("audit", help="Run fuzzing oracles against one or more models.")
    p_audit.add_argument(
        "--models",
        required=True,
        help="Comma-separated model names (e.g., emt or mace-mp-small,orb-v2).",
    )
    p_audit.add_argument(
        "--oracles",
        default=",".join(ALL_ORACLES),
        help=f"Comma-separated oracles from: {','.join(ALL_ORACLES)}",
    )
    p_audit.add_argument(
        "--subset",
        default="fast",
        choices=["emt", "fast", "standard"],
        help="Built-in seed structure subset.",
    )
    p_audit.add_argument("--device", default="cpu", help="Torch device (default: cpu for M3 reliability).")
    p_audit.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed.")
    p_audit.add_argument("--structures", type=Path, default=None, help="Optional CIF/extxyz file or directory.")
    p_audit.add_argument("--out", type=Path, default=Path("reports"), help="Output directory for JSON/MD/reproducers.")

    p_score = sub.add_parser("scorecard", help="Merge multiple report.json files into a unified ecosystem scorecard.")
    p_score.add_argument("reports", nargs="+", type=Path, help="Paths to report.json files.")
    p_score.add_argument("--out-md", type=Path, default=Path("reports/ecosystem_scorecard.md"))
    p_score.add_argument("--out-json", type=Path, default=Path("reports/ecosystem_scorecard.json"))

    args = parser.parse_args(argv)

    if args.cmd == "list-models":
        for m in list_models():
            console.print(f"  • {m}")
        return 0

    if args.cmd == "scorecard":
        merge_reports(args.reports, out_md=args.out_md, out_json=args.out_json)
        console.print(f"[bold green]Scorecard written to[/bold green] {args.out_md}")
        return 0

    model_names = [m.strip() for m in args.models.split(",") if m.strip()]
    oracles = [o.strip() for o in args.oracles.split(",") if o.strip()]

    console.print(f"[bold cyan]mlip-fuzz[/bold cyan] auditing [bold]{', '.join(model_names)}[/bold] ({', '.join(oracles)})")
    report = run_audit(
        model_names=model_names,
        oracles=oracles,
        subset=args.subset,
        device=args.device,
        seed=args.seed,
        structures_path=args.structures,
        output_dir=args.out,
    )

    counts = report.summary_counts()
    table = Table(title=f"Audit Summary (seed={report.seed})")
    table.add_column("Model")
    table.add_column("Oracle")
    table.add_column("PASS", justify="right", style="green")
    table.add_column("WARN", justify="right", style="yellow")
    table.add_column("FAIL", justify="right", style="bold red")
    table.add_column("ERROR", justify="right", style="magenta")

    for m, o in sorted({(f.model, f.oracle) for f in report.findings}):
        sub_f = [f for f in report.findings if f.model == m and f.oracle == o]
        table.add_row(
            m,
            o,
            str(sum(1 for x in sub_f if x.status == "PASS")),
            str(sum(1 for x in sub_f if x.status == "WARN")),
            str(sum(1 for x in sub_f if x.status == "FAIL")),
            str(sum(1 for x in sub_f if x.status == "ERROR")),
        )
    console.print(table)
    console.print(
        f"Total: [green]PASS={counts['PASS']}[/green]  [yellow]WARN={counts['WARN']}[/yellow]  "
        f"[bold red]FAIL={counts['FAIL']}[/bold red]  [magenta]ERROR={counts['ERROR']}[/magenta]"
    )
    if args.out:
        console.print(f"Reports saved under: [bold]{args.out / ('audit_' + report.timestamp)}[/bold]")
    return 1 if (counts["FAIL"] > 0 or counts["ERROR"] > 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
