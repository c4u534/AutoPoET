#!/usr/bin/env python3
"""Re-seal SESSION_MANIFEST.json: per-file bytes + SHA-512, and root_sha512 =
SHA-512 over the sorted lines "path:bytes:sha512\\n". Usage: reseal_manifest.py [--check]
Tracked set = every file under the workspace except build outputs."""
import hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"target", "__pycache__", "build", ".git", "wasm"}
SKIP_SUFFIX = (".elf", ".so", ".a", ".class", ".o", ".pyc", ".zip", ".c.bak")
SKIP_FILES = {"SESSION_MANIFEST.json"}
# Cython-generated C and build trees are outputs, not sources.
SKIP_PREFIX = ("cython_ext/concordia_cy.c", "cython_ext/build")

def tracked():
    for d, dirs, fs in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), ROOT).replace(os.sep, "/")
            if f in SKIP_FILES or rel.endswith(SKIP_SUFFIX) or rel.startswith(SKIP_PREFIX):
                continue
            yield rel

def build():
    files = {}
    for rel in sorted(tracked()):
        data = open(os.path.join(ROOT, rel), "rb").read()
        files[rel] = {"bytes": len(data), "sha512": hashlib.sha512(data).hexdigest()}
    lines = "".join(f"{p}:{v['bytes']}:{v['sha512']}\n" for p, v in sorted(files.items()))
    return {"workspace_name": os.path.basename(ROOT), "file_count": len(files),
            "root_sha512": hashlib.sha512(lines.encode()).hexdigest(), "files": files}

if __name__ == "__main__":
    path = os.path.join(ROOT, "SESSION_MANIFEST.json")
    new = build()
    if "--check" in sys.argv:
        old = json.load(open(path))
        ok = old == new
        print(("MANIFEST OK" if ok else "MANIFEST MISMATCH"), new["file_count"], "files", new["root_sha512"][:16])
        sys.exit(0 if ok else 1)
    json.dump(new, open(path, "w"), indent=2)
    print("sealed", new["file_count"], "files root", new["root_sha512"])
