"""Run the project's native path tracer in a fresh directory and save its pixels as PNG."""
import argparse
from pathlib import Path
import os
import subprocess
import tempfile

from PIL import Image


ROOT = Path(__file__).resolve().parent
SCENES = {name: ROOT/("alpine_lake"+suffix+".json")
          for name,suffix in [("main",""),("east_bank","_east_bank"),
                              ("on_water","_on_water"),("clay","_clay")]}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--view",choices=SCENES,default="main")
    cli.add_argument("--tracer",type=Path,default=ROOT.parents[3]/"tmp"/"acg-build"/"cpu"/
                     ("path_tracer.exe" if os.name=="nt" else "path_tracer"))
    cli.add_argument("--width",type=int,default=672)
    cli.add_argument("--spp",type=int,default=32)
    cli.add_argument("--threads",type=int,default=min(os.cpu_count() or 1,256))
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    if args.width<3 or args.spp<1 or args.threads<1:
        cli.error("width, spp and threads must be positive (width >= 3)")
    dest=args.output.resolve()
    if dest.exists():
        cli.error(f"Output already exists: {dest}")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix=".alpine-render-") as work:
        command=[str(args.tracer.resolve()),"--scene",str(SCENES[args.view]),"--width",str(args.width),
                 "--height",str(round(args.width*2/3)),"--spp",str(args.spp),"--threads",str(args.threads),
                 "--bvh","sah","--mode","mis"]
        subprocess.run(command,cwd=work,check=True)
        with Image.open(Path(work)/"path.ppm") as frame:
            frame.save(dest,"PNG")
    print(dest)


if __name__=="__main__":
    main()
