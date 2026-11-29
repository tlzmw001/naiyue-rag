"""Browse or manage a local knowledge task trace archive."""

import argparse
import json
import logging
from pathlib import Path
import sqlite3
import sys

from ..core.application_settings import load_application_settings
from ..core.errors import SettingsError
from ..storage.trace_store import TraceReader, TraceStore, now_us
from ..validation.trace_export import export_task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    page = commands.add_parser("list")
    page.add_argument("--limit", type=int, default=50)
    page.add_argument("--cursor", nargs=2, metavar=("CREATED_US", "TASK_ID"))
    page.add_argument("--status")
    page.add_argument("--upstream-run-id")
    page.add_argument("--upstream-call-id")
    for name in ("show", "stage", "payload", "export", "delete"):
        command = commands.add_parser(name)
        command.add_argument("task_id")
        if name == "stage":
            command.add_argument("stage_event_id")
            command.add_argument("--cursor", type=int)
            command.add_argument("--limit", type=int, default=100)
        elif name == "payload":
            command.add_argument("event_id")
            command.add_argument("role")
            command.add_argument("ordinal", type=int)
        elif name == "export":
            command.add_argument("destination", type=Path)
            command.add_argument("--diagnostic", action="store_true")
    commands.add_parser("prune")
    args = parser.parse_args()
    try:
        settings = load_application_settings(args.config)
        path = settings.trace.path_at(settings.data_root)
        if not path.is_file():
            raise ValueError("trace_archive_not_found")
        reader = TraceReader(path)
        if args.command == "list":
            cursor = (int(args.cursor[0]), args.cursor[1]) if args.cursor else None
            result = reader.list_tasks(cursor, args.limit, filters={
                "run_status": args.status, "upstream_run_id": args.upstream_run_id,
                "upstream_call_id": args.upstream_call_id,
            })
        elif args.command == "show":
            result = reader.read_task(args.task_id)
        elif args.command == "stage":
            result = reader.read_stage(args.task_id, args.stage_event_id, args.cursor, args.limit)
        elif args.command == "payload":
            sys.stdout.buffer.write(reader.read_payload(args.task_id, {
                "event_id": args.event_id, "role": args.role, "ordinal": args.ordinal,
            }))
            return
        elif args.command == "export":
            result = export_task(reader, args.task_id, args.destination, diagnostic=args.diagnostic)
        else:
            with TraceStore(path) as store:
                if args.command == "delete":
                    result = store.delete_task(args.task_id)
                else:
                    result = store.prune_expired(now_us(), settings.trace.cleanup_batch_size)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, sqlite3.Error, SettingsError) as exc:
        logging.getLogger(__name__).error("trace_command_failed error_type=%s", type(exc).__name__)
        code = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
        parser.exit(1, (code if code.startswith("trace_") and code.isidentifier()
                        else "trace_command_failed") + "\n")


if __name__ == "__main__":
    main()
