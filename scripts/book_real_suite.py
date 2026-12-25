"""Prepare and score a private multi-work review; never upload source to CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, read_json, write_private
from src.books.real_book_suite import evaluate_real_book_suite, prepare_real_book_suite
from src.core.book_intelligence import BookChapter
from src.books.review_handoff import (reviewer_template, assemble_reviewer_files, preflight_shared_reviews,
                                      prepare_compression_handoff, export_compression_review)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    score = commands.add_parser("score")
    template = commands.add_parser("template")
    form = commands.add_parser("form", help="Create a blank offline form bound to the exact prepared bundle")
    assemble = commands.add_parser("assemble")
    preflight = commands.add_parser("preflight", help="Validate both submissions and frozen protocols without scoring")
    check = commands.add_parser("check-source", help="Check frozen input budgets before blind review")
    check.add_argument("--model-dir", type=Path, help="Include token checks with a pinned local snapshot")
    compare = commands.add_parser("compare-shared", help="Score both frozen protocols in a single local run")
    audit = commands.add_parser("audit-shared", help="Recount saved selections and check the frozen reports")
    audit.add_argument("--comparison", type=Path, required=True)
    audit.add_argument("--replay-model", action="store_true",
                       help="After recounting, rerun the pinned local scorer and require identical selections")
    for command in (compare, audit):
        command.add_argument("--model-dir", type=Path, required=True)
        command.add_argument("--source-check", type=Path, required=command is audit)
        command.add_argument("--review-check", type=Path, required=command is audit)
    compression_plan = commands.add_parser("compression-plan")
    compression_export = commands.add_parser("compression-export")
    for command in (prepare, score, template, form, assemble, check, preflight, compare, audit,
                    compression_plan, compression_export):
        command.add_argument("--input", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
    score.add_argument("--reviews", type=Path, required=True)
    template.add_argument("--reviewer-id", required=True)
    for command in (form, check, preflight, compare, audit):
        command.add_argument("--bundle", type=Path, required=True)
    form.add_argument("--reader", choices=("a", "b"), required=True)
    for command in (assemble, preflight, compare, audit, compression_export):
        command.add_argument("--review-a", type=Path, required=True)
        command.add_argument("--review-b", type=Path, required=True)
    for command in (check, preflight, compare, audit, compression_export):
        command.add_argument("--plan", type=Path, required=True)
    compression_export.add_argument("--work-id", required=True)
    compression_export.add_argument("--reader", choices=("a", "b"), required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private real-book suite CLI is disabled in GitHub Actions")
    if args.command == "compare-shared" and (args.source_check is None) != (args.review_check is None):
        parser.error("Supply --source-check and --review-check together")
    # Avoid an expensive run for an occupied path. The final write still uses exclusive creation.
    if args.command in ("compare-shared", "audit-shared") and (args.out.exists() or args.out.is_symlink()):
        raise FileExistsError(args.out)
    source = _record(read_json(args.input), ("works",))
    entries = []
    for row in _list(source["works"], 8):
        _record(row, ("genre", "work", "chapters"))
        chapters = [BookChapter(**_record(c, ("key", "title", "text")))
                    for c in _list(row["chapters"], 16)]
        entries.append({**row, "chapters": chapters})
    if args.command == "prepare":
        result = prepare_real_book_suite(entries)
    elif args.command == "form":
        from scripts.book_review_form import render_review_form
        from src.books.private_output import write_bytes_private

        page = render_review_form(entries, args.bundle, args.reader)
        write_bytes_private(args.out, page)
        print("Blank offline review form written locally.")
        return
    elif args.command == "template":
        result = reviewer_template(entries, args.reviewer_id)
    elif args.command == "assemble":
        result = assemble_reviewer_files(entries, read_json(args.review_a), read_json(args.review_b))
    elif args.command in ("check-source", "preflight", "compare-shared", "audit-shared"):
        from scripts.book_review_form import verify_bundle_bytes

        verify_bundle_bytes(prepare_real_book_suite(entries), args.bundle)
        plan = read_json(args.plan)
        if args.command == "check-source":
            from src.books.shared_review import preflight_shared_source

            result = preflight_shared_source(entries, plan, model_dir=args.model_dir)
        elif args.command == "compare-shared":
            from scripts.book_compression_review import calibration_rows
            from src.books.shared_review import compare_shared_reviews

            checks = ((read_json(args.source_check), read_json(args.review_check))
                      if args.source_check is not None else None)
            result = compare_shared_reviews(entries, read_json(args.review_a), read_json(args.review_b), plan,
                                            model_dir=args.model_dir, calibration_rows=calibration_rows(), checks=checks)
        elif args.command == "audit-shared":
            from src.books.review_audit import audit_shared_reviews

            replay_rows = None
            if args.replay_model:
                from scripts.book_compression_review import calibration_rows

                replay_rows = calibration_rows()
            result = audit_shared_reviews(entries, read_json(args.review_a), read_json(args.review_b), plan,
                                          model_dir=args.model_dir, source_check=read_json(args.source_check),
                                          review_check=read_json(args.review_check), comparison=read_json(args.comparison),
                                          replay_calibration_rows=replay_rows)
        else:
            result = preflight_shared_reviews(entries, read_json(args.review_a), read_json(args.review_b), plan)
    elif args.command == "compression-plan":
        result = prepare_compression_handoff(entries)
    elif args.command == "compression-export":
        result = export_compression_review(entries, read_json(args.review_a), read_json(args.review_b),
                                           read_json(args.plan), args.work_id, args.reader)
    else:
        result = evaluate_real_book_suite(entries, read_json(args.reviews))
    write_private(args.out, result)
    if args.command == "check-source" and result["all_outputs_fit"] is not True:
        print("Output token coverage incomplete. Check the private report before handoff.")
    print("Private real-book suite output written locally.")


if __name__ == "__main__":
    main()
