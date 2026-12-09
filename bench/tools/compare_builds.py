"""Compare two builds of the renderer with identical assets, seeds and CLI settings."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def run(command):
    result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"{command!r}\n{result.stdout}")
    return result.stdout


def render_cases(executable, assets, directory):
    directory.mkdir()
    help_text = run([executable, "--help"])
    names = help_text.split("--scene ", 1)[1].split()[0].split("|")
    cases = {name: [name] for name in names}
    cases["dof"] += ["--lens-radius", ".22", "--focus-distance", "6"]
    cases["motion"] += ["--shutter-close", "1"]
    for mode in ("mis", "bsdf"):
        cases[f"hdr-{mode}"] = ["sampling", "--mode", mode, "--environment", "studio-hdr.pfm"]
    cases["linear"] = ["cornell", "--accel", "linear"]
    cases["legacy-direct-off"] = ["cornell", "--direct", "off"]
    hashes = {}
    common = ["--width", "64", "--height", "40", "--spp", "12", "--depth", "12",
              "--seed", "19", "--threads", "4", "--resource-root", str(assets)]
    for label, arguments in cases.items():
        ppm, pfm = (directory / (label + ext) for ext in (".ppm", ".pfm"))
        run([executable, "--scene", *arguments, *common, "--output", ppm, "--linear-output", pfm])
        for image in (ppm, pfm):
            hashes[image.name] = hashlib.sha256(image.read_bytes()).hexdigest()
    normal = directory / "normal.ppm"
    preview = executable.with_name("normal_preview" + executable.suffix)
    run([preview, "--scene", "multi", "--width", "64", "--height", "40", "--output", normal])
    hashes[normal.name] = hashlib.sha256(normal.read_bytes()).hexdigest()
    return hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--resources", type=Path, default=Path("assets"))
    parser.add_argument("--output", required=True, type=Path, help="A new directory for raw images and checksums")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    reference = render_cases(args.reference.resolve(), args.resources.resolve(), args.output / "reference")
    candidate = render_cases(args.candidate.resolve(), args.resources.resolve(), args.output / "candidate")
    differences = sorted(name for name in reference.keys() | candidate.keys()
                         if reference.get(name) != candidate.get(name))
    report = {"reference": reference, "candidate": candidate, "differences": differences}
    (args.output / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if differences:
        raise SystemExit("Different outputs: " + ", ".join(differences))
    print(f"{len(reference)} byte-identical outputs. Report: {args.output / 'comparison.json'}")


if __name__ == "__main__":
    main()
