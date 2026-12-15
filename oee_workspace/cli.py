"""Command handlers for the verified local Workspace installation."""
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
                                outcome_ids=args.outcome,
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


def evidence_requirements(args) -> None:
    view = ops.read_assessment_requirements(args.dest, args.course, args.assessment,
                                            lock=args.lock, store=args.store)
    output = [
        f"{view['assessmentId']} @ {view['source']['releaseId']}",
        "Work", view["work"], "Criteria", view["criteria"], "Evidence", view["evidence"],
        "Outcomes assessed: " + ", ".join(view["outcomeIds"]),
    ]
    if view["interpretationNotice"]:
        output.append(view["interpretationNotice"])
    for heading, rows in (
        ("Reviewed requirements", view["reviewedRequirements"]),
        ("Optional practice", view["optionalPractice"]),
        ("Original documents", view["documents"]),
    ):
        if rows:
            output.append(heading)
            for row in rows:
                output.extend((row["sourceUrl"], row["markdown"].rstrip("\n")))
    output.extend(("Source links", *view["sourceLinks"]))
    sys.stdout.buffer.write(("\n\n".join(output) + "\n").encode("utf-8"))


def print_attempt(view: dict) -> None:
    output = [
        f"Attempt: {view['path'].as_posix()}",
        f"Revision: {view['revision']}",
        f"Assessment: {view['assessmentId']} @ {view['source']['releaseId']}",
        f"Recorded: {view['recordedAt']}",
        "Outcomes addressed: " + ", ".join(view["outcomeIds"]),
        "Outcomes assessed by the published requirements: " + ", ".join(view["assessmentOutcomeIds"]),
        f"Evaluation: {view['evaluationState']}",
    ]
    for artifact in view["artifacts"]:
        output.append(f"Artifact ({artifact['kind']}): {artifact['value']}")
    for observation in view["observations"]:
        output.append(f"Observation ({observation['kind']}): {observation['summary']}")
    if view["assistance"] is not None:
        assistance = view["assistance"]
        output.append(f"Assistance ({assistance['declaredMode']}): {assistance['summary']}")
    if view["evaluation"] is not None:
        evaluation = view["evaluation"]
        output.extend([
            f"Reported evaluator: {evaluation['reviewerLabel']} ({evaluation['evaluatorKind']})",
            f"Reported review date: {evaluation['reviewedAt']}",
            f"Criteria summary: {evaluation['criteriaSummary']}",
            f"Reported limitations: {evaluation['limitations']}",
        ])
    sys.stdout.buffer.write(("\n".join(output) + "\n").encode("utf-8"))


def evidence_show(args) -> None:
    print_attempt(ops.read_attempt(args.dest, args.path, lock=args.lock, store=args.store))


def evidence_update(args) -> None:
    report = None
    metadata = (args.evaluator_kind, args.reviewer, args.criteria_summary, args.limitations)
    if args.decision is not None:
        if any(field is None for field in metadata):
            invalid("a reported decision requires evaluator kind, reviewer, criteria summary and limitations",
                    "WSC011")
        report = ops.ReportedEvaluation(args.decision, *metadata)
    elif any(field is not None for field in metadata):
        invalid("evaluation details require an explicit decision", "WSC011")
    observations = (
        [("self-note", value) for value in args.note]
        + [("automated-check", value) for value in args.check_summary]
    )
    print_attempt(ops.update_attempt(
        args.dest, args.path, expected_revision=args.revision, artifact_paths=args.artifact,
        observations=observations, outcome_ids=args.outcome, evaluation=report,
        clear_evaluation=args.clear_evaluation, lock=args.lock, store=args.store,
    ))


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
    print(ops.EXPORT_PRIVACY_NOTICE)


def assessment_context(args) -> None:
    context = ops.read_assessment_context(args.dest, args.code,
                                          lock=args.lock, store=args.store)
    # ASCII escapes keep JSON portable even on Windows legacy stdout encodings.
    print(json.dumps(context, ensure_ascii=True, sort_keys=True, indent=2))


def open_workspace(args) -> None:
    from .launcher import prepare_workspace, serve_workspace
    if args.no_browser:
        selection = prepare_workspace(args.dest, args.runtime, create=args.create)
        print(f"Verified learner folder: {selection['root']}")
        print(f"Selected source: {selection['source']['releaseId']}")
        print("Use oee-workspace open PATH to start a browser session.")
        return
    if not sys.stderr.isatty():
        incomplete("open Workspace from an interactive terminal to receive the one-time code", "WSC003")

    def announce(url, code):
        print(f"Workspace URL: {url}", flush=True)
        print("Use Stop Workspace or Ctrl+C to close this session.", flush=True)
        print(f"One-time Workspace code: {code}", file=sys.stderr, flush=True)

    def on_ready(root):
        from .command import remember
        remember(args.runtime, root)

    serve_workspace(args.dest, args.runtime, create=args.create, announce=announce,
                    report=lambda message: print(message, flush=True), on_ready=on_ready)


def _terminal_safe(text: object, limit: int = 120) -> str:
    """Untrusted peer text for the host console: printable characters only."""
    cleaned = "".join(char if char.isprintable() else " " for char in str(text))
    return cleaned[:limit]


def share_room(args) -> None:
    """Start the local session and an invite-only room (WSC-001, WS-I27).

    The local session starts exactly like ``open`` (folder choice, pairing
    code, browser); collaboration creation then runs on the manager's own
    thread, the invitation is printed here and shown in the browser panel,
    and approvals happen in that panel. A relay failure never touches local
    study (WSC-013), and stopping the local session ends the room.
    """
    from .collab import (
        CollabError, MAX_INVITE_HOURS, MAX_PARTICIPANTS, MIN_INVITE_HOURS,
        MIN_PARTICIPANTS, resolve_relay_url,
    )
    from .launcher import serve_workspace

    try:
        relay = resolve_relay_url(getattr(args, "relay", None))
    except CollabError as exc:
        incomplete(f"collaboration unavailable: {_terminal_safe(exc)} "
                   "Your local workspace is unaffected.", "WSC003")
    participants = getattr(args, "participants", 12)
    expiry_hours = getattr(args, "expiry_hours", 24)
    if not MIN_PARTICIPANTS <= participants <= MAX_PARTICIPANTS:
        incomplete(f"participant limit must be {MIN_PARTICIPANTS}-{MAX_PARTICIPANTS}.",
                   "WSC003")
    if not MIN_INVITE_HOURS <= expiry_hours <= MAX_INVITE_HOURS:
        incomplete(f"invitation expiry must be {MIN_INVITE_HOURS}-{MAX_INVITE_HOURS} hours.",
                   "WSC003")
    runtime = getattr(args, "runtime", None)
    if runtime is None:
        incomplete("Run the installed oee-workspace command.", "WSC003")
    if not sys.stderr.isatty():
        incomplete("start collaboration from an interactive terminal to receive the "
                   "one-time code", "WSC003")

    def announce(url, code):
        print(f"Workspace URL: {url}", flush=True)
        print("Use Stop Workspace or Ctrl+C to close this session.", flush=True)
        print(f"One-time Workspace code: {code}", file=sys.stderr, flush=True)
        print("Pairing opens the Collaboration panel. The invitation link "
              "prints here when the room is ready.", flush=True)

    def on_ready(root):
        from .command import remember
        remember(runtime, root)

    def on_invite(url, room_id, relay_url):
        print("Collaboration session started.", flush=True)
        print(f"Relay: {_terminal_safe(relay_url, 200)}", flush=True)
        print(f"Room: {_terminal_safe(room_id, 200)}", flush=True)
        print(f"Invitation (share privately; expires in {expiry_hours}h): "
              f"{_terminal_safe(url, 500)}", flush=True)
        print("The relay operator can read chat and shared lessons in this phase.",
              flush=True)
        print("Approvals happen in the browser Collaboration panel. "
              "Use Ctrl+C or Stop Workspace to end the session.", flush=True)

    def on_event(kind, payload):
        if kind == "join.request":
            print(f"Join request in the Collaboration panel: "
                  f"{_terminal_safe(payload.get('displayName', ''), 40)} "
                  f"key {_terminal_safe(payload.get('publicKeyFingerprint', ''), 16)}",
                  flush=True)
        elif kind == "error":
            print(f"[error] {_terminal_safe(payload.get('message', ''))}", flush=True)

    serve_workspace(
        args.dest, runtime, create=args.create, announce=announce,
        report=lambda message: print(message, flush=True), on_ready=on_ready,
        launch_browser=not getattr(args, "no_browser", False),
        collaboration={"relay": relay, "participants": participants,
                       "expiry_hours": expiry_hours, "start": True,
                       "landing": "collaboration",
                       "on_invite": on_invite, "on_event": on_event})



class BuildVersion(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        from .command import version
        print(version())
        parser.exit()


def parser(runtime: Path | None = None) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="oee-workspace", description=(
        "Run oee-workspace to resume your last folder or choose one. "
        "Use create PATH for a new folder and open PATH for an existing one."))
    p.add_argument("--version", action=BuildVersion, nargs=0, help="show source build and pinned versions")
    commands = p.add_subparsers(dest="command", required=True)

    def release_options(parser):
        if runtime is None:
            # Only the verification harness supplies disposable locks and stores.
            parser.add_argument("--lock", type=Path)
            parser.add_argument("--store", type=Path)
        else:
            parser.set_defaults(lock=ops.ROOT / "oee-curriculum.lock.json", store=runtime / "store")

    def dest_option(parser, *, required=True):
        parser.add_argument("--dest", type=Path, required=required,
                            default=None if required else (ops.ROOT if runtime else Path(".")),
                            help="existing learner-owned destination directory")

    def browser_command(name, description):
        launch = commands.add_parser(name, help=description)
        launch.add_argument("--no-browser", action="store_true",
                            help="verify the folder and source without starting the listener")
        if name == "create":
            launch.add_argument("folder", type=Path, nargs="?", help="new study folder (default: prompt; Enter = ~/OEE Study)")
        else:
            launch.add_argument("folder", type=Path, nargs="?", help="existing folder (default: last opened)")
        launch.set_defaults(run=open_workspace, runtime=runtime, create=name == "create")

    browser_command("open", "open a verified local browser session")
    browser_command("create", "create a new study folder and open it")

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
    init.add_argument("--outcome", action="append", help="outcome addressed by this attempt; repeat to select more")
    dest_option(init)
    init.set_defaults(run=evidence_init)
    ev_check = ev_cmds.add_parser("check", help="validate one local pinned attempt")
    release_options(ev_check)
    ev_check.add_argument("--path", type=Path, required=True)
    dest_option(ev_check)
    ev_check.set_defaults(run=evidence_check)

    requirements = ev_cmds.add_parser("requirements", help="read the published work, criteria and evidence")
    requirements.add_argument("--course", required=True)
    requirements.add_argument("--assessment", required=True)
    release_options(requirements)
    dest_option(requirements)
    requirements.set_defaults(run=evidence_requirements)

    show = ev_cmds.add_parser("show", help="open an attempt with its current revision")
    update = ev_cmds.add_parser("update", help="explicitly edit an existing attempt")
    for command in (show, update):
        command.add_argument("--path", type=Path, required=True)
        release_options(command)
        dest_option(command)
    show.set_defaults(run=evidence_show)
    update.add_argument("--revision", required=True, help="current revision from evidence show")
    update.add_argument("--artifact", action="append", default=[], help="existing relative learner file")
    update.add_argument("--note", action="append", default=[], help="add a self-note")
    update.add_argument("--check-summary", action="append", default=[], help="add a reported check observation")
    update.add_argument("--outcome", action="append", help="set the outcomes addressed by this attempt")
    decision = update.add_mutually_exclusive_group()
    decision.add_argument("--decision", choices=("met", "not-met", "insufficient"))
    decision.add_argument("--clear-evaluation", action="store_true")
    update.add_argument("--evaluator-kind", choices=("self", "human"))
    update.add_argument("--reviewer", help="label supplied for the reported evaluator")
    update.add_argument("--criteria-summary")
    update.add_argument("--limitations", help="limitations supplied for the reported evaluation")
    update.set_defaults(run=evidence_update)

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

    share = commands.add_parser(
        "share",
        help="start the local session and an invite-only collaboration room")
    share.add_argument("folder", nargs="?", type=Path,
                       help="existing study folder (default: last opened)")
    share.add_argument("--no-browser", action="store_true",
                       help="serve without opening the browser automatically")
    share.add_argument("--relay",
                       help="relay base URL (default: OEE_COLLAB_RELAY_URL, then the reference relay)")
    share.add_argument("--participants", type=int, default=12,
                       help="participant limit, 2-50 (default 12)")
    share.add_argument("--expiry-hours", type=int, default=24,
                       help="invitation expiry in hours, 1-168 (default 24)")
    share.set_defaults(run=share_room)
    return p


def main(argv: list[str] | None = None, *, runtime: Path | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        argv = ["open"]
    try:
        args = parser(runtime).parse_args(argv)
        if args.run is open_workspace:
            if runtime is None:
                incomplete("Run the installed oee-workspace command.", "WSC003")
            from .command import choose
            args.dest = args.folder
            if args.dest is None:
                args.dest, args.create = choose(runtime, no_browser=args.no_browser, create=args.create)
        elif args.run is share_room:
            if runtime is None:
                incomplete("Run the installed oee-workspace command.", "WSC003")
            from .command import choose
            args.runtime = runtime
            args.dest = args.folder
            args.create = False
            if args.dest is None:
                args.dest, args.create = choose(
                    runtime, no_browser=args.no_browser, create=False)
        elif runtime is not None and args.command not in ("doctor", "resources", "assessment-context", "share"):
            from .launcher import study_folder
            args.dest = study_folder(args.dest, runtime)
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
