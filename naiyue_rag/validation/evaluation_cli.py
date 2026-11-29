"""CLI dispatch for standalone evaluation commands."""

from argparse import SUPPRESS

from ..core.application_settings import load_application_settings
from .evaluation_inputs import EvaluationError


def register(commands):
    from . import curation_cli
    curation_cli.register(commands)
    options = {
        "prepare": ("scenarios", "corpus-ref", "source-root"),
        "stages": ("questions", "corpus-manifest"),
        "evidence": ("runs",),
        "score": ("run", "gold", "k"),
        "pair": ("scenarios", "task", "corpus-manifest", "chat-model"),
        "review": ("runs", "rubric"),
        "report": ("reviews", "runs"),
    }
    for name, fields in options.items():
        command = commands.add_parser(name)
        command.add_argument("--output", required=True)
        if name in ("stages", "evidence", "pair"):
            command.add_argument("--config", default=SUPPRESS)
        for field in fields:
            kwargs = {"nargs": "+"} if field in ("runs", "k") else {}
            if field == "k":
                kwargs["type"] = int
            command.add_argument("--" + field, required=True, **kwargs)
        if name == "pair":
            command.add_argument("--main-agent-catalog")
            command.add_argument("--reference-context")
        if name == "report":
            command.add_argument("--scores", nargs="+", default=[])


def _dispatch(args):
    name = args.eval_command
    if name == "curate":
        from . import curation_cli
        return curation_cli.dispatch(args)
    if name in ("stages", "evidence", "pair"):
        if not args.config:
            raise EvaluationError("evaluation_config_required")
        settings = load_application_settings(args.config)
    if name == "prepare":
        from .evaluation_dataset import prepare
        prepare(args.scenarios, args.corpus_ref, args.source_root, args.output)
        return 0
    if name == "stages":
        from .evaluation_stages import run_stages
        return run_stages(settings, args.questions, args.corpus_manifest, args.output)
    if name == "evidence":
        from .evaluation_score import evidence
        from .evaluation_stages import isolated
        return evidence(isolated(settings), args.runs, args.output)
    if name == "score":
        from .evaluation_score import score
        return score(args.run, args.gold, args.k, args.output)
    if name == "pair":
        from .evaluation_pair import run_pair
        return run_pair(settings, args.scenarios, args.task, args.corpus_manifest,
                        args.chat_model, args.output, args.main_agent_catalog, args.reference_context)
    if name == "review":
        from .evaluation_review import prepare_review
        return prepare_review(args.runs, args.rubric, args.output)
    from .evaluation_review import report
    return report(args.runs, args.reviews, args.output, args.scores)

def dispatch(args):
    try:
        return _dispatch(args)
    except (OSError, KeyError, TypeError, ValueError) as error:
        if getattr(error, "code", None):
            raise EvaluationError(error.code) from None
        raise EvaluationError("evaluation_invalid_input") from None
