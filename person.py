"""One local command to cast a full, clothed character from a current FaceKit head."""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

from tools.review import VIEWS, write_review
from tools.proportions import HEAD, LIMITS

HERE = Path(__file__).resolve().parent
TOOLS = HERE / "tools"


def locate(key, marker, *roots):
    if os.getenv(key):
        return Path(os.environ[key]).expanduser().resolve()
    return next((r.resolve() for r in roots if (r / marker).is_file()), roots[0])


def executable(key, default, fallback):
    name = os.path.expanduser(
        os.getenv(key) or (default if Path(default).is_file() else fallback)
    )
    return shutil.which(name) or name


BLENDER = executable(
    "BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender", "blender"
)
FACE = locate(
    "FACEKIT_ROOT",
    "outputs/FaceKit/gnm-cast/actor.sh",
    HERE.parent / "FaceKit",
    HERE.parent,
)
BODY = locate(
    "BODYKIT_ROOT",
    "outputs/body38/Gallery-V38.blend",
    HERE.parent / "BodyKit",
    FACE.parent / "BodyKit",
    FACE.parent.parent / "2026-12-19/he",
)
N = FACE / "outputs/FaceKit/gnm-cast"
GALLERY = BODY / "outputs/body38/Gallery-V38.blend"
P = BODY / "work/flow6/PalmLab"
M = BODY / "work/body35"
PY = executable("HUMANKIT_PYTHON", "/opt/homebrew/anaconda3/bin/python", sys.executable)


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(value, why):
    if not value:
        raise ValueError(why)


def number(v, lo, hi):
    return type(v) in (float, int) and lo <= v <= hi


def parse(d):
    require(
        isinstance(d, dict)
        and set(d) <= {"actor", "body", "wardrobe", "skin_linear", "surface"},
        "Unexpected field",
    )
    require(
        isinstance(d.get("actor"), str)
        and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,36}", d["actor"]),
        "Invalid FaceKit ID",
    )
    b = d.get("body")
    require(
        isinstance(b, dict)
        and set(b)
        <= {
            "base",
            "height_cm",
            "identity",
            "larynx_mm",
            "shoulders",
            "waist",
            "hips",
            *LIMITS,
            *HEAD,
        },
        "Invalid body",
    )
    require(b.get("base") in ("Leif", "Mira"), "Specify a BodyKit base of Leif or Mira")
    require(
        number(b.get("height_cm"), 145, 205),
        "Specify an adult MHR target height of 145–205 cm",
    )
    for k in ["shoulders", "waist", "hips"]:
        require(number(b.setdefault(k, 0.0), -1.0, 1.0), k)
    for key, limit in LIMITS.items():
        if key in b:
            require(number(b[key], -limit, limit), key)
    for key, limits in HEAD.items():
        if key in b:
            require(number(b[key], *limits), key)
    if "larynx_mm" in b:
        require(number(b["larynx_mm"], 0.0, 6.0), "larynx_mm must be 0–6 mm")
    if "identity" in b:
        v = b["identity"]
        require(
            isinstance(v, list) and len(v) == 45 and all(number(x, -3, 3) for x in v),
            "Expected 45 MHR coefficients",
        )
    w = d.setdefault("wardrobe", {})
    require(
        isinstance(w, dict) and set(w) <= {"knit", "chino"},
        "Only fitted knit and chino are supported",
    )
    for k, color in [("knit", "#435960"), ("chino", "#323238")]:
        v = w.setdefault(k, color)
        require(
            isinstance(v, str) and re.fullmatch("#[0-9a-fA-F]{6}", v),
            k + " must be #RRGGBB",
        )
    if "skin_linear" in d:
        v = d["skin_linear"]
        require(
            isinstance(v, list)
            and len(v) == 3
            and all(number(x, 0.005, 0.95) for x in v),
            "Invalid linear skin RGB",
        )
    params = d.setdefault("surface", {})
    limits = {
        "Grain": (0, 1.6),
        "Freckles": (0, 1.6),
        "Warmth": (0, 1.6),
        "Scatter": (0, 1),
        "Vellus": (0, 1.55),
        "Nails": (0, 1),
        "Roughness": (0.32, 0.7),
        "Hand relief": (0, 1.7),
        "Foot relief": (0, 1.7),
    }
    require(
        isinstance(params, dict)
        and all(k in limits and number(x, *limits[k]) for k, x in params.items()),
        "Invalid Gallery surface controls",
    )
    return d


def verified(actor):
    f = N / "review" / actor / "hair-v3"
    path = f / "Head.blend"
    v = read(f / "validated.json")
    require(
        v["actor"] == actor
        and v["version"] == "hair-v3"
        and v["output"] == digest(path),
        "Invalid head or checksum",
    )
    require(
        set(v["actions"]) == set("blink happy sad surprise concern wink".split()),
        "Missing actions",
    )
    return path, v


def references(folder):
    """Catch common input mistakes before FaceKit reserves a fresh actor ID."""
    require((folder / "brief.txt").read_text().strip(), "Missing character brief")
    sheet = folder / "sheet.png"
    files = [
        folder / (name + ".png")
        for name in ("front", "profile", "oblique", "smile", "opposite")
    ]
    if sheet.exists():
        require(
            not any(p.exists() for p in files), "Choose a sheet or individual views"
        )
        files = [sheet]
    else:
        files = files[:2] + [p for p in files[2:] if p.exists()]
    for path in files:
        with path.open("rb") as f:
            header = f.read(24)
        require(
            len(header) == 24
            and header[:8] == b"\x89PNG\r\n\x1a\n"
            and header[12:16] == b"IHDR",
            f"Expected PNG at {path}",
        )
        width, height = struct.unpack(">II", header[16:])
        require(
            width > 0 and width == height and (path != sheet or width % 2 == 0),
            f"Check image dimensions at {path}",
        )
    return files


def dependencies(base, fresh, fit_only=False):
    body = [
        P / "MHR-LICENSE.txt",
        *(P / (name + ".py") for name in ("rig", "dress", "mesh")),
        P / "db" / base / "Mira.json",
        M / "lod0.npz",
        M / "rig.npz",
        M / "kit/source/mhr/__init__.py",
    ]
    groups = {
        "BODYKIT_ROOT": body,
        "HUMANKIT_PYTHON": [Path(PY)],
    }
    if not fit_only:
        body.extend(
            [
                GALLERY,
                *(
                    P / (name + ".py")
                    for name in ("fit", "nodes", "surface_in", "wardrobe")
                ),
            ]
        )
        groups["BLENDER"] = [Path(BLENDER)]
    if fresh:
        groups["FACEKIT_ROOT"] = [
            N / "actor.sh",
            N / "actor.py",
            N / "material/build.py",
            N / "orbit/build.sh",
            N / "hair/build.py",
            N.parent / "paired-shape/joint.py",
            N.parent / "profile-form/observe.py",
            N.parent / "gulf/window/Window.blend",
            FACE / "work/gnm-cast/model.tflite",
            FACE / "work/profile-form/model.tflite",
            FACE / "work/profile-form/gnm_head.npz",
            FACE / "work/profile-form/runtime/bin/python",
            FACE / "work/env/bin/python",
        ]
    return groups


def missing_files(base, fresh, fit_only=False):
    missing = {}
    for key, files in dependencies(base, fresh, fit_only).items():
        for file in files:
            mode = (
                os.X_OK
                if key in ("BLENDER", "HUMANKIT_PYTHON") or file.name == "python"
                else os.R_OK
            )
            if not file.is_file() or not os.access(file, mode):
                missing.setdefault(key, []).append(str(file))
    if fresh and not shutil.which("zsh"):
        missing["PATH"] = ["zsh"]
    return missing


def doctor(base, actor=None):
    """Check the requested lane without reserving a name or running Blender."""
    missing = missing_files(base, actor is None)
    if "HUMANKIT_PYTHON" not in missing:
        try:
            probe = subprocess.run(
                [
                    PY,
                    "-B",
                    "-c",
                    "from importlib.util import find_spec; print(' '.join(k for k in ('torch','numpy','scipy') if not find_spec(k)))",
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=15,
            )
            if probe.stdout.strip():
                missing["HUMANKIT_PYTHON"] = probe.stdout.split()
        except (OSError, subprocess.SubprocessError):
            missing["HUMANKIT_PYTHON"] = ["Cannot run " + PY]
    if actor is not None:
        parse({"actor": actor, "body": {"base": base, "height_cm": 175}})
        try:
            verified(actor)
        except (OSError, ValueError, KeyError, TypeError) as err:
            missing["FACEKIT_ROOT"] = [str(err)]
    return {
        "ready": not missing,
        "mode": "refit" if actor else "create",
        "base": base,
        "paths": {
            "FACEKIT_ROOT": str(FACE),
            "BODYKIT_ROOT": str(BODY),
            "HUMANKIT_PYTHON": PY,
            "BLENDER": BLENDER,
        },
        "missing": missing,
    }


def preflight(spec, refs):
    missing = missing_files(spec["body"]["base"], bool(refs))
    require(not missing, "Missing local dependencies\n" + json.dumps(missing, indent=2))
    if refs:
        actor = spec["actor"]
        for parent in ("new", "review", "review/references", "orbit/data", "lab"):
            require(
                not (N / parent / actor).exists(),
                f"Choose an unused FaceKit ID for --refs. Found {actor}",
            )
        references(refs)
        return None
    return verified(spec["actor"])


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("spec", type=Path, nargs="?")
    p.add_argument(
        "--doctor",
        action="store_true",
        help="Report local prerequisites as JSON. No model or input folder required",
    )
    p.add_argument("--actor", help="Check an existing FaceKit ID with --doctor")
    p.add_argument(
        "--base",
        choices=["Leif", "Mira"],
        help="Check a BodyKit base with --doctor (default Leif)",
    )
    p.add_argument("--out", type=Path, help="Unused output directory for this build")
    p.add_argument(
        "--check-inputs",
        action="store_true",
        help="Inspect local files and input structure, then exit without creating a take",
    )
    p.add_argument(
        "--refs",
        type=Path,
        help="Build a fresh FaceKit head first from this approved reference folder",
    )
    p.add_argument(
        "--body-refs",
        type=Path,
        help="Fit stature-normalized silhouettes from a body turnaround or full-length photos",
    )
    p.add_argument(
        "--fit-only",
        action="store_true",
        help="Write fitted.json and body-fit.json without a head or Blender",
    )
    p.add_argument("--quality", default="studio", choices=["proof", "studio"])
    args = p.parse_args()
    if args.doctor:
        if (
            args.spec
            or args.refs
            or args.out
            or args.check_inputs
            or args.body_refs
            or args.fit_only
        ):
            p.error("--doctor only needs an optional --base and --actor")
        report = doctor(args.base or "Leif", args.actor)
        print(json.dumps(report, indent=2))
        if not report["ready"]:
            raise SystemExit(2)
        return
    if not args.spec or args.actor is not None or args.base:
        p.error("provide a spec for a build. --actor and --base are for --doctor")
    if not args.check_inputs and not args.out:
        p.error("provide --out for a build")
    if args.fit_only and (not args.body_refs or args.refs):
        p.error("--fit-only requires --body-refs and cannot create a head with --refs")
    spec = parse(read(args.spec))
    actor = spec["actor"]
    if args.fit_only:
        missing = missing_files(spec["body"]["base"], False, fit_only=True)
        require(
            not missing, "Missing body dependencies\n" + json.dumps(missing, indent=2)
        )
        source = None
    else:
        source = preflight(spec, args.refs)
    if args.body_refs:
        fit_cmd = [
            PY,
            "-B",
            TOOLS / "body_fit.py",
            args.body_refs.resolve(),
            "--height",
            str(spec["body"]["height_cm"]),
        ]
    if args.check_inputs:
        if args.body_refs:
            result = subprocess.run(
                [*fit_cmd, "--inspect"], capture_output=True, text=True
            )
            if result.returncode:
                p.error(
                    result.stderr.strip().splitlines()[-1]
                    if result.stderr.strip()
                    else "Body reference inspection failed"
                )
            for view, record in json.loads(result.stdout)["views"].items():
                print(view, ", ".join(record["bands"]))
        print(
            "Ready",
            actor,
            "from",
            args.refs or (source[0] if source else args.body_refs),
        )
        return
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    state = dict(status="running", seconds={})

    def save():
        (dest / "status.json").write_text(json.dumps(state, indent=2))

    def run(stage, *cmd, cwd=dest):
        state["stage"] = stage
        save()
        print(stage, flush=True)
        t = time.monotonic()
        log = dest / (stage + ".log")
        with log.open("w") as f:
            r = subprocess.run(
                list(map(str, cmd)),
                cwd=cwd,
                stdout=f,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
        state["seconds"][stage] = round(time.monotonic() - t, 2)
        if r.returncode:
            raise RuntimeError(
                f"{log} (exit {r.returncode})\n"
                + log.read_text(errors="replace")[-1750:]
            )

    def blend(stage, file):
        run(
            stage,
            BLENDER,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            file,
            "-t",
            "8",
            "--python-exit-code",
            "1",
            "-P",
            TOOLS / (stage + ".py"),
        )

    try:
        if args.body_refs:
            # Validate and fit before spending a fresh FaceKit actor ID.
            inputs = dict(spec, palmlab=str(P), mhr=str(M))
            (dest / "fit-input.json").write_text(json.dumps(inputs, indent=2))
            run("body-fit", *fit_cmd)
            spec = parse(read(dest / "fitted.json"))
            require(
                spec["actor"] == actor
                and spec["body"]["height_cm"] == inputs["body"]["height_cm"],
                "Fitter changed actor or height",
            )
            report = read(dest / "body-fit.json")
            state["body_fit"] = report["train"]
            print("Body fit", report["train"], *report["warnings"], flush=True)
            if args.fit_only:
                state.update(status="fitted", stage="complete")
                print(dest / "fitted.json", flush=True)
                return
        if args.refs:
            run(
                "cast",
                "zsh",
                N / "actor.sh",
                actor,
                args.refs.resolve(),
                "--hair-kit",
                cwd=FACE,
            )
        head, validation = source or verified(actor)
        job = dict(
            **spec,
            head=str(head),
            sha256=validation["output"],
            curves=validation["curves"],
            quality=args.quality,
            palmlab=str(P),
            mhr=str(M),
        )
        (dest / "job.json").write_text(json.dumps(job, indent=2))
        if args.refs:
            inputs = references(args.refs) + [args.refs / "brief.txt"]
            (dest / "references.json").write_text(
                json.dumps({p.name: digest(p) for p in inputs}, indent=2)
            )
        blend("extract", head)
        blend("gallery", GALLERY)
        run("body", PY, "-B", TOOLS / "form.py")
        run("bridge", PY, "-B", P / "fit.py")
        run("layers", PY, "-B", P / "dress.py")
        blend("assemble", head)
        scene = dest / "Person.blend"
        blend("check", scene)
        require(read(dest / "checks.json")["passed"], "Check failed")
        try:
            blend("studio", scene)
        except RuntimeError:
            # Some Metal drivers abort inside kernel compilation before
            # the first frame. Retry only this specific transient failure.
            log = dest / "studio.log"
            if "MetalKernelPipeline" not in log.read_text(errors="ignore") or any(
                (dest / "views").glob("*.png")
            ):
                raise
            log.rename(dest / "studio-compile.log")
            state["seconds"]["studio-compile"] = state["seconds"].pop("studio")
            blend("studio", scene)
        if args.body_refs:
            run("proportions", PY, "-B", TOOLS / "body_eval.py")
            state["proportions"] = read(dest / "body-proportions.json")
        state["views"] = {s: digest(dest / "views" / (s + ".png")) for s in VIEWS}
        require(digest(head) == job["sha256"], "Input changed")
        state.update(status="verified", stage="review", scene_sha256=digest(scene))
        save()
        write_review([dest], dest / "review.html")
        state.update(stage="complete")
        print(dest / "review.html", flush=True)
        print(scene, flush=True)
    except Exception:
        state["status"] = "failed"
        raise
    finally:
        save()


if __name__ == "__main__":
    main()
