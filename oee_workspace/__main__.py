"""Current-only, offline OEE Workspace command line (WS-I08).

python -m oee_workspace {doctor,course,study,note,resources,evidence,status,export}
Requires Python >= 3.11, an installed OEE Toolkit and a reviewed release
lock with an independently verified installed archive; no Git checkout. No curriculum Markdown parser, network, model, grader or daemon.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from . import operations as ops
from .evidence import EvidenceIssue, incomplete, invalid
from .local import PublicationError
from .study import StudyWorkspace


def doctor(args) -> None:
    # The probe course is a canonical OEE source, not an invented project alias.
    if sys.version_info < (3, 11):
        incomplete("Python >= 3.11 is required", "WSC003")
    checked = ops.read_course(args.dest, "SEF1", lock=args.lock, store=args.store)
    print("OEE Workspace doctor: passed (offline)")
    print(f"  Python: {sys.version_info.major}.{sys.version_info.minor}")
    print("  Toolkit: first-party, installed release")
    print(f"  Probe course: {checked['course']} @ {checked['source']['releaseId']}")
    print("  Checks: structural source only; educational review still required")


def course_add(args) -> None:
    plan = ops.plan_course(args.dest, args.code, lock=args.lock, store=args.store,
                           labs=args.labs, exercises=args.exercises)
    checked = plan["source"]
    print(f"{'Preview' if args.preview else 'Plan'}: {plan['code']} @ "
          f"{checked['releaseId']} (manifest: {checked['manifestSha256']})")
    for rel, _, preserved in plan["entries"]:
        print(f"  {'preserve' if preserved else 'create'} {rel.as_posix()}")
    print(f"Canonical source: {plan['url']}")
    print(plan["notice"])
    if args.preview:
        print("Preview only; no workspace files or directories changed.")
        return
    created = ops.publish_course_plan(plan)
    print(f"Created {len(created)} new file(s); existing learner work preserved.")


def note_add(args) -> None:
    rel = ops.create_note(args.dest, args.path, preview=args.preview)
    if args.preview:
        print(f"Preview: create {rel.as_posix()}; no files changed.")
    else:
        print(f"Created note: {rel.as_posix()}")


def study_action(args) -> None:
    workspace = StudyWorkspace(args.dest, args.lock, args.store)
    action = args.study_command
    if action == "catalog":
        result = workspace.catalog()
    elif action == "resume":
        result = workspace.resume()
    elif action == "select":
        result = {"revision": workspace.select(args.code, args.module, args.lesson,
                                               expected=args.revision)}
    elif action == "mark":
        result = {"revision": workspace.mark_activity(expected=args.revision)}
    else:
        result = {"revision": workspace.link_work(args.path, expected=args.revision)}
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def resources_check(args) -> None:
    result = ops.check_resource_map(args.dest, args.map, lock=args.lock, store=args.store)
    mapping = result["mapping"]
    print("Resource mapping: structurally passed")
    print(f"  Canonical source: {mapping['curriculum']['course']} @ "
          f"{mapping['curriculum']['releaseId']}")
    print(f"  Editorial status: {mapping['status']}")
    if mapping["status"] != "reviewed":
        print("  Publication: not permitted until independent mapping review")
    print(f"  Outstanding mapping gaps: {result['warningCount']}")
    print("  This does not certify educational adequacy.")


def evidence_init(args) -> None:
    result = ops.create_attempt(args.dest, args.course, args.assessment,
                                lock=args.lock, store=args.store)
    print(f"Created a new unreviewed evidence attempt: {result['path'].as_posix()}")
    print(f"Source: {result['course']} @ {result['releaseId']}; assessment: {result['assessmentId']}")
    print("No evaluation, grading or learner completion was inferred.")


def evidence_check(args) -> None:
    report = ops.check_attempt(args.dest, args.path, lock=args.lock, store=args.store)
    if report["outcome"] != "valid":
        item = report["findings"][0]
        raise EvidenceIssue(item["code"], report["outcome"], item["message"])
    print(f"Evidence record: valid structure and pinned references ({report['record']})")
    print(f"  Source: {report['course']} @ {report['releaseId']}")
    print(f"  Review: {report['review']['status']} "
          "(learner-reported; reviewer identity unverified)")
    print(f"  Reported decision: {report['review']['decision'] or 'unevaluated'}")
    print("  Referenced outcomes: " + ", ".join(report["outcomeIds"]))
    if report["review"]["decision"] is not None:
        print("  Reported limitations: " + json.dumps(report["review"]["limitations"]))
    print("  Educational achievement: not determined")


def status(args) -> None:
    projection = ops.evidence_status(args.dest, args.course, lock=args.lock, store=args.store)
    for item in projection["courses"]:
        print(f"{item['course']} @ {item['releaseId']}:")
        attempts = [
            record for record in projection["records"]
            if record["outcome"] == "valid"
            and record["course"] == item["course"]
            and record["releaseId"] == item["releaseId"]
            and record["manifestSha256"] == item["manifestSha256"]
        ]
        for row in item["assessments"]:
            print(f"  {row['assessmentId']}: reported attempt states "
                  f"{','.join(row['reportedStates'])} (attempts: {row['attempts']})")
            preparation = row["evidencePreparation"]
            print("    Preparation references: "
                  f"{preparation['attemptsWithArtifactReferences']} attempt(s) with artifacts, "
                  f"{preparation['attemptsWithObservations']} with observations")
            for attempt in attempts:
                if attempt["assessmentId"] != row["assessmentId"]:
                    continue
                review = attempt["review"]
                print(f"    Attempt {attempt['attemptId']}: "
                      f"{review['decision'] or 'unevaluated'}; "
                      f"evaluator: {review['evaluatorKind'] or 'none'}; "
                      f"outcomes: {', '.join(attempt['outcomeIds'])}")
                if review["decision"] is not None:
                    print("      Reported reviewer (unverified): "
                          + json.dumps(review["reviewerLabel"]))
                    print("      Reported limitations: "
                          + json.dumps(review["limitations"]))
        for row in item["outcomes"]:
            for assessment_id, decisions in row["reportedDecisionsByAssessment"].items():
                if decisions:
                    print(f"  {row['outcomeId']} / {assessment_id} reported decisions: "
                          + ", ".join(decisions))
            if row["outstandingAssessmentIds"]:
                print(f"  {row['outcomeId']} outstanding required decisions: "
                      + ", ".join(row["outstandingAssessmentIds"]))
        coverage = ("recorded" if item["allRequiredAssessmentDecisionsRecorded"]
                    else "outstanding")
        print(f"  Required outcome/assessment decision coverage: {coverage} "
              "(not mastery)")
        print("  Study activity: not tracked by evidence status")
        print("  Completion: not determined by Workspace")
    if not projection["courses"]:
        print("No valid assessment attempts found for a selected OEE source.")
    for record in projection["records"]:
        if record["outcome"] != "valid":
            for finding in record["findings"]:
                print(f"  {record['record']}: {finding['code']} {finding['message']}")
    counts = projection["counts"]
    print("Record integrity: " + ", ".join(
        f"{key}={counts[key]}" for key in ("valid", "invalid", "incomplete")))
    print("Reported human reviews are not identity-verified.")
    if counts["invalid"]:
        invalid("one or more evidence records are invalid", "WSC005")
    if counts["incomplete"]:
        incomplete("one or more evidence records require missing sources/artifacts",
                   "WSC003")


def export(args) -> None:
    result = ops.export_attempts(args.dest, args.attempt, args.output,
                                 lock=args.lock, store=args.store)
    print(f"Exported {result['count']} explicitly selected attempt(s): "
          f"{result['path'].as_posix()}")
    print("No artifact bytes or unrelated workspace records included.")
    print("Review user-authored text for private data before sharing.")


def assessment_context(args) -> None:
    context = ops.read_assessment_context(args.dest, args.code,
                                          lock=args.lock, store=args.store)
    # ASCII escapes keep JSON portable even on Windows legacy stdout encodings.
    print(json.dumps(context, ensure_ascii=True, sort_keys=True, indent=2))


def open_prototype(args) -> None:
    from .launcher import prepare_workspace
    selection = prepare_workspace(args.dest, args.runtime, create=args.create)
    print(f"Verified learner folder: {selection['root']}")
    print(f"Selected source: {selection['source']['releaseId']}")
    print("Launcher prototype only: local browser transport is not implemented yet.")
    print("Continue with the existing offline CLI or ordinary Markdown files.")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, prog="python -m oee_workspace")
    commands = p.add_subparsers(dest="command", required=True)

    def release_options(parser):
        parser.add_argument("--lock", type=Path, default=None,
                            help="reviewed release lock (default: selected workspace/oee-curriculum.lock.json)")
        parser.add_argument("--store", type=Path, default=None,
                            help="existing trusted installed-release cache")

    def dest_option(parser, *, required=True):
        parser.add_argument("--dest", type=Path, required=required,
                            default=None if required else Path("."),
                            help="existing learner-owned destination directory")

    launch = commands.add_parser("open", help="verify local launcher prototype")
    launch.add_argument("--prototype", action="store_true", required=True,
                        help="explicitly select prototype mode (no HTTP listener)")
    launch.add_argument("--dest", type=Path, required=True, help="learner folder")
    launch.add_argument("--runtime", type=Path, required=True, help="installed runtime directory")
    launch.add_argument("--create", action="store_true", help="create a new learner folder")
    launch.set_defaults(run=open_prototype)

    doc = commands.add_parser("doctor", help="probe local Toolkit and exact course source")
    release_options(doc)
    dest_option(doc, required=False)
    doc.set_defaults(run=doctor)

    context = commands.add_parser("assessment-context", help="read verified original assessment requirements (JSON)")
    context.add_argument("code")
    release_options(context)
    dest_option(context, required=False)
    context.set_defaults(run=assessment_context)

    course = commands.add_parser("course", help="course workspace operations")
    courses = course.add_subparsers(dest="course_command", required=True)
    add = courses.add_parser("add", help="stage a new canonical course workspace")
    add.add_argument("code")
    release_options(add)
    dest_option(add)
    add.add_argument("--preview", action="store_true", help="show changes without writing")
    add.add_argument("--labs", action="store_true", help="include optional lab log")
    add.add_argument("--exercises", action="store_true", help="include optional exercise notes")
    add.set_defaults(run=course_add)

    study = commands.add_parser("study", help="browse the signed catalog and resume local study")
    study_commands = study.add_subparsers(dest="study_command", required=True)
    catalog = study_commands.add_parser("catalog", help="show the verified navigation catalog as JSON")
    resume = study_commands.add_parser("resume", help="show the current topic and state revision")
    select = study_commands.add_parser("select", help="select an exact course, module and lesson")
    select.add_argument("code")
    select.add_argument("module", type=int)
    select.add_argument("lesson", type=int)
    mark = study_commands.add_parser("mark", help="record study activity for the selected topic")
    link = study_commands.add_parser("link", help="link an existing learner file to the selected topic")
    link.add_argument("path", type=Path)
    for command in (catalog, resume, select, mark, link):
        release_options(command)
        dest_option(command)
        command.set_defaults(run=study_action)
    for command in (select, mark, link):
        command.add_argument("--revision", required=True,
                             help="revision from resume, or 'new' for an absent study state")

    note = commands.add_parser("note", help="ordinary Markdown notes")
    notes = note.add_subparsers(dest="note_command", required=True)
    note_create = notes.add_parser("add", help="create an empty Markdown file without replacing work")
    dest_option(note_create)
    note_create.add_argument("--path", type=Path, required=True, help="relative Markdown path")
    note_create.add_argument("--preview", action="store_true")
    note_create.set_defaults(run=note_add)

    resources = commands.add_parser("resources", help="public resource maps")
    resource_cmds = resources.add_subparsers(dest="resource_command", required=True)
    check = resource_cmds.add_parser("check", help="validate one exact-release-keyed v3 map")
    release_options(check)
    dest_option(check, required=False)
    check.add_argument("--map", type=Path, required=True)
    check.set_defaults(run=resources_check)

    ev = commands.add_parser("evidence", help="learner assessment evidence")
    ev_cmds = ev.add_subparsers(dest="evidence_command", required=True)
    init = ev_cmds.add_parser("init", help="create fresh unreviewed UUID attempt")
    release_options(init)
    init.add_argument("--course", required=True)
    init.add_argument("--assessment", required=True)
    dest_option(init)
    init.set_defaults(run=evidence_init)
    ev_check = ev_cmds.add_parser("check", help="validate one local pinned attempt")
    release_options(ev_check)
    ev_check.add_argument("--path", type=Path, required=True)
    dest_option(ev_check)
    ev_check.set_defaults(run=evidence_check)

    status_command = commands.add_parser("status", help="read-only assessment projection")
    release_options(status_command)
    dest_option(status_command)
    status_command.add_argument("--course", help="optional empty-course projection")
    status_command.set_defaults(run=status)

    export_command = commands.add_parser("export", help="write selected local evidence JSON")
    release_options(export_command)
    dest_option(export_command)
    export_command.add_argument("--output", type=Path, required=True)
    export_command.add_argument("--attempt", action="append", required=True,
                                help="UUID to include; repeat for additional attempts")
    export_command.set_defaults(run=export)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if sys.version_info < (3, 11):
            incomplete("Python >= 3.11 is required", "WSC003")
        args.run(args)
    except EvidenceIssue as exc:
        print(f"{exc.code} [{exc.kind}]: {exc}", file=sys.stderr)
        return 3 if exc.kind == "incomplete" else 1
    except (PublicationError, FileExistsError, PermissionError) as exc:
        print(f"WSC004 [invalid]: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, UnicodeError, KeyError,
            subprocess.TimeoutExpired) as exc:
        print(f"WSC999 [internal]: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
