"""Run the hands-on labs.

  python labs/lab.py list
  python labs/lab.py start 1                       create labs/work/1-cdc-apply with the data and starter files
  python labs/lab.py check 1                       check your files
  python labs/lab.py check 1 --solution            check the reference solution
  python labs/lab.py test                          prove every starter fails and every solution passes (CI)
"""
import argparse
import shutil
import sys
import tempfile
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import load

LABS = Path(__file__).resolve().parent
WORK = LABS / "work"
NAMES = sorted(p.parent.name for p in LABS.glob("[0-9]-*/check.py"))


class Report:
    def __init__(self):
        self.results = []

    def ok(self, name, passed, evidence=""):
        self.results.append((name, bool(passed), str(evidence)))

    @property
    def failed(self):
        return {name for name, passed, _ in self.results if not passed}

    def show(self):
        for name, passed, evidence in self.results:
            print(f"  {'PASS' if passed else 'FAIL'}  {name}" + (f"\n        {evidence}" if evidence else ""))
        print(f"\n{len(self.results) - len(self.failed)} of {len(self.results)} checks passed.")


def prepare(name, work, source):
    module = load(LABS / name / "check.py")  # first: without the packages this fails and must leave no folder behind
    work.mkdir(parents=True, exist_ok=True)
    for f in (LABS / name / source).iterdir():
        if f.is_file():
            shutil.copy(f, work / f.name)
    if source == "starter" and hasattr(module, "setup"):  # data for the learner to explore; checks build their own
        module.setup(work)
    return module


def run_checks(module, work):
    report = Report()
    try:
        module.check(work, report)
    except Exception as err:  # learner code can fail in any way; show it as a failed check
        frames = [f for f in traceback.extract_tb(err.__traceback__) if Path(f.filename).parent == work]
        where = f" ({Path(frames[-1].filename).name}:{frames[-1].lineno})" if frames else ""
        report.ok("runs without an error", False, f"{type(err).__name__}{where}: {err}")
    return report


def fresh(name, source):
    """Check starter or solution files in a temporary directory."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp).resolve()
        module = prepare(name, work, source)
        return run_checks(module, work), getattr(module, "STARTER_FAILS", set())


def lab_name(text):
    """Accept "1" as well as "1-cdc-apply"."""
    return next((name for name in NAMES if name.split("-")[0] == text), text)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # Windows uses an old code page when the output goes to a file
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    start = sub.add_parser("start")
    start.add_argument("lab", type=lab_name, choices=NAMES)
    start.add_argument("--reset", action="store_true", help="delete your work on this lab and start again")
    check = sub.add_parser("check")
    check.add_argument("lab", type=lab_name, choices=NAMES)
    check.add_argument("--solution", action="store_true")
    sub.add_parser("test")
    args = parser.parse_args()

    if args.command == "list":
        for name in NAMES:
            title = (LABS / name / "README.md").read_text(encoding="utf-8").splitlines()[0].lstrip("# ")
            print(f"{name:22} {title}")
        return 0

    if args.command == "start":
        work = WORK / args.lab
        if work.exists() and not args.reset:
            print(f"{work} already exists. Your files were not changed. Use --reset to delete them and start again.")
            return 1
        shutil.rmtree(work, ignore_errors=True)
        prepare(args.lab, work, "starter")
        print(f"Ready: {work}\nInstructions: {LABS / args.lab / 'README.md'}\nThen run: python labs/lab.py check {args.lab}")
        return 0

    if args.command == "check":
        if args.solution:
            report, _ = fresh(args.lab, "solution")
        else:
            work = WORK / args.lab
            if not work.exists():
                print(f"Start the lab first: python labs/lab.py start {args.lab}")
                return 1
            report = run_checks(load(LABS / args.lab / "check.py"), work)
        report.show()
        return 1 if report.failed else 0

    bad = 0
    with ProcessPoolExecutor(max_workers=4) as pool:
        jobs = {(n, s): pool.submit(fresh, n, s) for n in NAMES for s in ("starter", "solution")}
        for (name, source), job in jobs.items():
            report, starter_fails = job.result()
            expected = set(starter_fails) if source == "starter" else set()
            good = report.failed == expected and len(report.results) > 0
            bad += not good
            print(f"{'ok  ' if good else 'FAIL'} {name} {source}: {len(report.results)} checks, failing: {sorted(report.failed) or 'none'}")
            if not good:
                print(f"     expected failing: {sorted(expected) or 'none'}")
                report.show()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
