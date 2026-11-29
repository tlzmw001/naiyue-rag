"""Command-line wiring for offline dataset curation."""


from pathlib import Path


def register(commands):
    curate = commands.add_parser("curate")
    sub = curate.add_subparsers(dest="curate_command", required=True)
    scan = sub.add_parser("scan")
    scan.add_argument("--config", required=True)
    scan.add_argument("--output", required=True, type=Path)
    scan.add_argument("--task-id", action="append")
    scan.add_argument("--from", dest="start")
    scan.add_argument("--to", dest="end")
    scan.add_argument("--seed")
    scan.add_argument("--normal", type=int)
    scan.add_argument("--interesting", type=int)
    scan.add_argument("--resume", action="store_true")
    scan.add_argument("--archive", type=Path)

    annotate = sub.add_parser("annotate")
    annotate.add_argument("--batch", required=True, type=Path)
    annotate.add_argument("--candidate", required=True)
    annotate.add_argument("--draft", type=Path)
    annotate.add_argument("--config")
    annotate.add_argument("--model")

    review = sub.add_parser("review")
    review.add_argument("--batch", required=True, type=Path)
    review.add_argument("--proposal")
    review.add_argument("--revision")
    review.add_argument("--decision", choices=("accept", "needs_material", "link_existing", "discard"))
    review.add_argument("--reviewer")
    review.add_argument("--reason")
    review.add_argument("--target")
    export = sub.add_parser("export")
    export.add_argument("--batch", required=True, type=Path)
    export.add_argument("--previous", type=Path)
    export.add_argument("--baseline", type=Path)
    export.add_argument("--output", required=True, type=Path)


def dispatch(args):
    if args.curate_command == "export":
        from .curation_publish import export
        return export(args)
    if args.curate_command in {"annotate", "review"}:
        from . import curation_review
        return getattr(curation_review, args.curate_command)(args)
    from ..core.application_settings import load_application_settings
    from .curation_scan import scan
    return scan(args, load_application_settings(args.config))
