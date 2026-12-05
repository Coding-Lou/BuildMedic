#!/usr/bin/env python3
"""BuildMedic tasks: publish sample content, break/fix the build, evaluate triage.

Runs inside the "tools" container (see the Makefile).
"""
from __future__ import annotations

import argparse
import base64
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CASES = REPO / "eval" / "cases"
RESULTS = REPO / "eval" / "results"
JOB = "game-build"
BUILD_TIMEOUT = 600


# --- Perforce -----------------------------------------------------------------

@contextmanager
def workspace(user: str, password: str, depot_path: str):
    """A throwaway client of depot_path, deleted afterwards (free tier: 20 clients)."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "ws"
        root.mkdir()
        client = f"bm-tools-{user}-{os.getpid()}"
        env = {**os.environ, "P4USER": user, "P4CLIENT": client,
               "P4TICKETS": f"{tmp}/tickets", "P4IGNORE": ".p4ignore",
               # p4 takes its current directory from PWD, which cwd= does not update.
               "PWD": str(root)}

        def p4(*args: str, stdin: str | None = None, check: bool = True) -> str:
            result = subprocess.run(["p4", *args], input=stdin, env=env, cwd=root,
                                    capture_output=True, text=True)
            if check and result.returncode != 0:
                raise RuntimeError(f"p4 {' '.join(args)}: {result.stderr.strip()}")
            return result.stdout

        p4.client = client
        p4("login", stdin=password + "\n")
        p4("client", "-i", stdin=(
            f"Client: {client}\nOwner: {user}\nRoot: {root}\n"
            "Options: allwrite clobber nocompress unlocked nomodtime rmdir\n"
            f"View:\n\t{depot_path}/... //{client}/...\n"))
        try:
            p4("sync", "-q", check=False)  # an empty depot path is not an error here
            yield root, p4
        finally:
            p4("revert", "-k", f"//{client}/...", check=False)
            p4("client", "-d", client, check=False)


def submit_if_changed(p4, description: str) -> int | None:
    p4("reconcile", f"//{p4.client}/...")  # picks up adds, edits and deletes
    if not p4("opened", check=False).strip():
        return None
    output = p4("submit", "-d", description)
    match = re.search(r"Change (\d+) submitted|renamed change (\d+) and submitted", output)
    if not match:
        raise RuntimeError(f"unexpected submit output:\n{output}")
    return int(match.group(1) or match.group(2))


def mirror(user: str, password: str, source: Path, depot_path: str, description: str) -> int | None:
    """Make depot_path match the local directory source."""
    with workspace(user, password, depot_path) as (root, p4):
        for child in root.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()
        shutil.copytree(source, root, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("bin", "obj", "artifacts", "TestResults"))
        return submit_if_changed(p4, description)


def restore_game() -> int | None:
    return mirror("dev", os.environ["P4_DEV_PASSWORD"], REPO / "sample-game", "//game/main",
                  "Restore known-good state")


def load_case(name: str) -> dict:
    path = CASES / name / "case.json"
    if not path.is_file():
        available = ", ".join(sorted(p.name for p in CASES.iterdir() if p.is_dir()))
        raise SystemExit(f"unknown case '{name}'. Available: {available}")
    return json.loads(path.read_text())


def apply_case(name: str) -> int:
    case = load_case(name)
    with workspace("dev", os.environ["P4_DEV_PASSWORD"], "//game/main") as (root, p4):
        shutil.copytree(CASES / name / "files", root, dirs_exist_ok=True)
        change = submit_if_changed(p4, case["description"])
    if change is None:
        raise SystemExit(f"case '{name}' changed nothing - is the build already broken this way?")
    return change


# --- Jenkins ------------------------------------------------------------------

class Jenkins:
    def __init__(self) -> None:
        self.url = os.environ["JENKINS_URL"].rstrip("/")
        token = f"{os.environ['JENKINS_ADMIN_ID']}:{os.environ['JENKINS_ADMIN_PASSWORD']}"
        self.auth = "Basic " + base64.b64encode(token.encode()).decode()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, path: str, method: str = "GET", headers: dict | None = None) -> bytes:
        request = urllib.request.Request(self.url + path, method=method,
                                         headers={"Authorization": self.auth, **(headers or {})})
        with self.opener.open(request, timeout=30) as response:
            return response.read()

    def json(self, path: str):
        return json.loads(self.request(path))

    def trigger(self) -> None:
        crumb = self.json("/crumbIssuer/api/json")
        header = {crumb["crumbRequestField"]: crumb["crumb"]}
        try:
            self.request(f"/job/{JOB}/build", "POST", header)
        except urllib.error.HTTPError as error:
            if error.code != 400:  # 400: the job has parameters by now
                raise
            self.request(f"/job/{JOB}/buildWithParameters", "POST", header)

    def builds(self) -> list[dict]:
        tree = "builds[number,result,building,displayName,duration,description]"
        return self.json(f"/job/{JOB}/api/json?tree={tree}")["builds"]

    def wait_for_change(self, change: int) -> dict:
        """Wait for the first finished build that includes this changelist."""
        deadline = time.time() + BUILD_TIMEOUT
        while time.time() < deadline:
            matching = []
            for build in self.builds():
                found = re.search(r"@(\d+)", build.get("displayName") or "")
                if found and int(found.group(1)) >= change:
                    matching.append(build)
            if matching:
                first = min(matching, key=lambda b: b["number"])
                if not first["building"] and first["result"]:
                    return first
            time.sleep(5)
        raise SystemExit(f"timed out waiting for a build of changelist {change}")

    def wait_for_number(self, minimum: int) -> dict:
        deadline = time.time() + BUILD_TIMEOUT
        while time.time() < deadline:
            done = [b for b in self.builds()
                    if b["number"] >= minimum and not b["building"] and b["result"]]
            if done:
                return min(done, key=lambda b: b["number"])
            time.sleep(5)
        raise SystemExit("timed out waiting for the build")

    def failed_stages(self, number: int) -> list[str]:
        stages = self.json(f"/job/{JOB}/{number}/wfapi/describe").get("stages", [])
        return [s["name"] for s in stages if s["status"] == "FAILED"]

    def artifact(self, number: int, name: str) -> bytes | None:
        try:
            return self.request(f"/job/{JOB}/{number}/artifact/{name}")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise


# --- Evaluation ---------------------------------------------------------------

def score(expected: dict, triage: dict | None, change: int) -> dict:
    if not triage or triage.get("status") != "ok":
        return {"scored": False}
    got = triage["diagnosis"]
    checks = {
        "category": got["category"] == expected["category"],
        "file": Path(got["suspect_file"].split("#")[0]).name == expected["file"],
        "changelist": got["suspect_changelist"] == str(change),
    }
    return {"scored": True, **checks, "correct": all(checks.values())}


def ensure_green(jenkins: Jenkins) -> None:
    change = restore_game()
    if change is not None:
        build = jenkins.wait_for_change(change)
    else:
        finished = [b for b in jenkins.builds() if not b["building"] and b["result"]]
        if not finished:
            raise SystemExit("no finished build yet - run 'make seed' first")
        build = max(finished, key=lambda b: b["number"])
    if build["result"] != "SUCCESS":
        raise SystemExit(f"baseline build #{build['number']} is {build['result']}, not SUCCESS")


def evaluate(names: list[str]) -> int:
    jenkins = Jenkins()
    names = names or sorted(p.name for p in CASES.iterdir() if p.is_dir())
    cases = {name: load_case(name) for name in names}
    ensure_green(jenkins)
    rows = []
    try:
        for name, case in cases.items():
            print(f"== {name}: submitting broken change", flush=True)
            change = apply_case(name)
            build = jenkins.wait_for_change(change)
            raw = jenkins.artifact(build["number"], "triage.json")
            triage = json.loads(raw) if raw else None
            # wfapi also marks skipped stages FAILED, so only the first one is meaningful.
            failed = jenkins.failed_stages(build["number"])[:1]
            row = {
                "case": name, "change": change, "build": build["number"],
                "result": build["result"], "failed_stages": failed,
                "reproduced": build["result"] == "FAILURE" and case["failing_stage"] in failed,
                "expected": case["expected"], "triage": triage,
                **score(case["expected"], triage, change),
            }
            rows.append(row)
            verdict = ("correct" if row.get("correct") else "WRONG") if row["scored"] else "not scored"
            print(f"   build #{row['build']} {row['result']} in {failed}; triage: {verdict}", flush=True)
            ensure_green(jenkins)
    finally:
        restore_game()
    write_report(rows)
    return 0 if all(row["reproduced"] for row in rows) else 1


def write_report(rows: list[dict]) -> None:
    scored = [r for r in rows if r["scored"]]
    reproduced = sum(r["reproduced"] for r in rows)
    mark = lambda row, key: ("yes" if row[key] else "no") if row["scored"] else "-"
    lines = [
        "# Triage evaluation", "",
        f"Run: {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}", "",
        f"- Broken builds failing at the expected stage: {reproduced}/{len(rows)}",
    ]
    if scored:
        models = sorted({r["triage"]["model"] for r in scored})
        lines.append(f"- Diagnoses fully correct: {sum(r['correct'] for r in scored)}/{len(scored)} "
                     f"(model: {', '.join(models)})")
    else:
        lines.append("- Diagnoses: not measured (the triage agent returned no diagnosis)")
    if len(scored) < len(rows):
        reasons = sorted({(r["triage"] or {}).get("reason", "no triage.json") for r in rows if not r["scored"]})
        lines.append(f"- Not scored: {len(rows) - len(scored)} ({'; '.join(reasons)})")
    lines += ["", "| case | change | build | reproduced | category | file | changelist | correct |",
              "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['case']} | {r['change']} | #{r['build']} | {'yes' if r['reproduced'] else 'NO'} "
                     f"| {mark(r, 'category')} | {mark(r, 'file')} | {mark(r, 'changelist')} "
                     f"| {mark(r, 'correct')} |")
    lines += ["", "\"Correct\" means category, file and changelist all match case.json. "
              "Read the root-cause text in the JSON as well: this score does not judge it."]
    report = "\n".join(lines) + "\n"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"eval-{stamp}.md").write_text(report)
    (RESULTS / f"eval-{stamp}.json").write_text(json.dumps(rows, indent=2))
    print("\n" + report + f"\nSaved to eval/results/eval-{stamp}.md")


# --- Commands -----------------------------------------------------------------

def publish() -> None:
    admin, password = os.environ["P4ADMIN_USER"], os.environ["P4ADMIN_PASSWORD"]
    change = mirror(admin, password, REPO / "shared-library", "//build/jenkins-lib",
                    "Publish Jenkins shared library")
    print(f"shared library: {'change ' + str(change) if change else 'already up to date'}")
    change = restore_game()
    print(f"sample game:    {'change ' + str(change) if change else 'already up to date'}")

    jenkins = Jenkins()
    if not jenkins.builds():
        # Polling only starts after the job has recorded one checkout.
        print("starting the first build ...", flush=True)
        jenkins.trigger()
        build = jenkins.wait_for_number(1)
        print(f"build #{build['number']}: {build['result']}")
        if build["result"] != "SUCCESS":
            raise SystemExit("first build failed - see http://localhost:8080/job/game-build/")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("publish", help="submit library and sample game")
    commands.add_parser("break", help="submit one broken change").add_argument("case")
    commands.add_parser("fix", help="restore the known-good game")
    commands.add_parser("eval", help="run broken cases and score triage").add_argument("cases", nargs="*")
    args = parser.parse_args()

    if args.command == "publish":
        publish()
    elif args.command == "break":
        change = apply_case(args.case)
        print(f"Submitted change {change} ({args.case}). Jenkins will pick it up within a minute.")
    elif args.command == "fix":
        change = restore_game()
        print(f"Submitted change {change}." if change else "Nothing to fix.")
    else:
        return evaluate(args.cases)
    return 0


if __name__ == "__main__":
    sys.exit(main())
