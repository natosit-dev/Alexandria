"""Small CLI exposing the same operations as the workstation."""
import argparse
import json
from pathlib import Path
import sys
from .library import Library, atomic_json, read_json
from . import discover, acquire, index

def emit(data, output=None):
    if output:
        atomic_json(Path(output), data)
    else:
        print(json.dumps(data, indent=2, ensure_ascii=False))

def main(argv=None):
    p = argparse.ArgumentParser(prog="alexandria")
    p.add_argument("--library", default=str(Path.home() / "Documents" / "Alexandria-Library"))
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("collections")
    for name in ("discover", "plan", "updates"):
        c = sub.add_parser(name)
        c.add_argument("--collections", nargs="+", default=["base", "us-core", "terminology", "extensions", "prior-auth"])
        c.add_argument("--output")
        if name == "plan":
            c.add_argument("--packages-only", action="store_true")
            c.add_argument("--no-supplements", action="store_true")
    c = sub.add_parser("pull")
    c.add_argument("plan")
    c.add_argument("--refresh", action="store_true")
    c = sub.add_parser("dependencies")
    c.add_argument("--output")
    c = sub.add_parser("import")
    c.add_argument("path", nargs="+")
    c = sub.add_parser("index")
    c.add_argument("--repair", action="store_true")
    c = sub.add_parser("search")
    c.add_argument("query")
    c.add_argument("--specification")
    c.add_argument("--version")
    c.add_argument("--kind")
    c.add_argument("--resource-type")
    c.add_argument("--collection")
    c.add_argument("--fhir-version")
    sub.add_parser("verify")
    c = sub.add_parser("export")
    c.add_argument("--output")
    sub.add_parser("activity")
    sub.add_parser("ui")
    a = p.parse_args(argv)
    if a.command == "collections":
        emit(discover.collections())
        return 0
    if a.command == "ui":
        from .desktop import main as desktop
        return desktop(a.library)
    try:
        lib = Library(a.library, create=a.command == "init")
        progress = lambda message: print(message, file=sys.stderr, flush=True)
        cmd = a.command
        if cmd == "init":
            emit({"library": str(lib.root)})
        elif cmd in ("discover", "plan", "updates"):
            with lib.writer():
                inventory = discover.discover(lib, a.collections, progress=progress)
                if cmd == "plan":
                    result = discover.build_plan(lib, inventory, documentation=not a.packages_only,
                                                  supplementary=not a.no_supplements, progress=progress)
                elif cmd == "updates":
                    result = {"updates": discover.update_report(lib, inventory), "issues": inventory["issues"]}
                else:
                    result = inventory
            emit(result, a.output)
        elif cmd == "pull":
            with lib.writer():
                result = acquire.execute_plan(lib, read_json(a.plan), progress=progress, refresh=a.refresh)
                result["index"] = index.rebuild(lib, progress=progress)
            emit(result)
            return int(any(o["status"] in ("failed", "cancelled") for o in result["outcomes"]))
        elif cmd == "dependencies":
            emit(discover.dependency_plan(lib), a.output)
        elif cmd == "import":
            with lib.writer():
                result = [acquire.import_local(lib, path) for path in a.path]
                index.rebuild(lib, progress=progress)
            emit(result)
        elif cmd == "index":
            with lib.writer():
                emit(index.rebuild(lib, progress=progress, repair=a.repair))
        elif cmd == "search":
            emit(index.search(lib, a.query, a.specification, a.version, a.kind,
                              a.resource_type, a.collection, a.fhir_version))
        elif cmd == "verify":
            result = lib.verify()
            emit(result)
            return int(any(not r["ok"] for r in result))
        elif cmd == "export":
            emit(lib.inventory(), a.output)
        elif cmd == "activity":
            emit(lib.events())
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print(f"Alexandria: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
