"""Shadowfax's 3D scene, made ready for ShadowSnip's parts (1.8.0).

    pip install bpy pillow numpy scipy shapely fonttools brotli    # in a venv of its own
    python tools/skinart/prepare.py SHADOWFAX WORK      # a copy of its scene, changed
    bash WORK/scene/all.sh                              # about 40 minutes on two cores
    python tools/skinart/bake.py WORK/scene/out SHADOWFAX skinart

SHADOWFAX is a checkout of https://github.com/jh-infosec/shadowfax. Only needed
when the look changes: skinart/ holds the results. What is changed: the ring's
words, a copper and a graphite version of the metal and its lights, pale and
pressed keys, a teal lamp, and Faceplate's plates.
"""
import shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
shadowfax, work = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copytree(shadowfax / "scene", work / "scene", dirs_exist_ok=True)
shutil.copytree(shadowfax / "frontend" / "src" / "fonts", work / "frontend" / "src" / "fonts", dirs_exist_ok=True)
subprocess.run(["git", "apply", "--directory=scene", str(HERE / "scene.patch")], cwd=work, check=True)
shutil.copy(HERE / "all.sh", work / "scene" / "all.sh")
(work / "scene" / "out").mkdir(exist_ok=True)
subprocess.run([sys.executable, "textures.py"], cwd=work / "scene", check=True)
