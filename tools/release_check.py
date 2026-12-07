"""One local acceptance command for an installed wdε wheel on its actual host."""

import argparse
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import numpy
import scipy
import wde
from wde.player_export import player_index

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",action="append",choices=("chromium","firefox","webkit"),default=[])
    a=parser.parse_args()
    node=shutil.which("node")
    if not node:
        parser.error("Node.js 22+ is required; decoder tests must not be silently skipped")
    node_version=subprocess.check_output([node,"--version"],text=True).strip()
    if int(node_version.lstrip("v").split(".")[0])<22:
        parser.error("Node.js 22+ is required")
    installed=importlib.metadata.version("wde-codec")
    if installed != wde.__version__:
        raise RuntimeError(f"installed metadata/source version mismatch {installed} vs {wde.__version__}")
    assets=player_index().parent
    for file in ("index.html","decoder.js","encoder.js","app.js","style.css","tokens.css",
                 "fonts/Righteous-Regular.ttf","fonts/Poppins-Regular.ttf","fonts/Poppins-SemiBold.ttf",
                 "fonts/Righteous-OFL.txt","fonts/Poppins-OFL.txt"):
        if not (assets/file).is_file():
            raise RuntimeError(f"missing packaged player asset: {file}")
    expected=ROOT/"design-system/offline-audio-player/tokens.css"
    if (assets/"tokens.css").read_bytes()!=expected.read_bytes():
        raise RuntimeError("runtime tokens differ from the generated design system")
    print(json.dumps({"wde":installed,"platform":platform.platform(),"python":platform.python_version(),
        "numpy":numpy.__version__,"scipy":scipy.__version__,"node":node_version,
        "installed_assets":True},indent=2),flush=True)
    subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],cwd=ROOT,check=True)
    for file in [assets/"decoder.js",assets/"encoder.js",assets/"app.js",*sorted((ROOT/"tests").glob("*.cjs"))]:
        subprocess.run([node,"--check",str(file)],check=True)
    subprocess.run([sys.executable,"-m","wde","--version"],check=True)
    subprocess.run([sys.executable,"-m","wde","player","--url"],check=True)
    for engine in a.browser:
        subprocess.run([sys.executable,str(ROOT/"tests/smoke_browser.py"),"--engine",engine],cwd=ROOT,check=True)
    print("Installed wheel local acceptance: PASS",flush=True)


if __name__=="__main__":
    main()
