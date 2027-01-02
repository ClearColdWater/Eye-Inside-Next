"""Test shipped Java classes and their offline payload in a fresh game directory."""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from package import BUILD, ROOT, VERSION, PREFIX, build
from test_java import gson_jar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path,
                        default=ROOT / f"dist/eye-inside-next-{VERSION}-{build.PLATFORM}.jar")
    parser.add_argument("--gson", type=Path)
    args = parser.parse_args()
    jar = args.jar.resolve()
    with zipfile.ZipFile(jar) as archive:
        manifest = json.loads(archive.read(PREFIX + "manifest.json"))
        mod = json.loads(archive.read("fabric.mod.json"))
        if manifest["version"] != VERSION or manifest["platform"] != build.PLATFORM:
            raise ValueError("Wrong package version or platform")
        if mod["id"] != "stronghold-trainer" or mod["version"] != VERSION:
            raise ValueError("Unexpected mod identity")
        if any("custom-cores/" in name or name.startswith("cores/") for name in manifest["files"]):
            raise ValueError("Unexpected user data in release")
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        work = Path(temp)
        game = work / "Offline game 测试"
        gson = work / "gson.jar"
        shutil.copyfile(args.gson or gson_jar(), gson)
        cp = os.pathsep.join(map(str, (work, gson, jar)))
        tests = ROOT / "tests/java"
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-cp", cp, "-d", work,
                        tests / "InstallerSmoke.java", tests / "SessionSmoke.java"], check=True)
        # The Java process cannot find a development Python, compiler, or MinGW runtime via PATH.
        java = [shutil.which("java"), "-Dfile.encoding=UTF-8", "-cp", cp]
        env = dict(os.environ, PYTHONHOME=str(work / "absent"), PYTHONPATH=str(work / "absent"),
                   PATH=os.path.join(os.environ["SystemRoot"], "System32") if os.name == "nt" else "")
        if build.PLATFORM == "windows-x64":
            subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-cp", cp, "-d", work,
                            tests / "NativeModelsSmoke.java"], check=True)
            models = []
            with zipfile.ZipFile(jar) as archive:
                for name in archive.namelist():
                    if name.startswith("models/") and name.endswith(".zip"):
                        folder = work / Path(name).stem
                        with zipfile.ZipFile(io.BytesIO(archive.read(name))) as model:
                            model.extractall(folder)
                        models.append(str(Path(folder.name) / "model"))
            subprocess.run([*java, "NativeModelsSmoke", *models], cwd=work, env=env, check=True, timeout=180)
        for test, location in (("InstallerSmoke", game), ("SessionSmoke", game / ".eye_inside_next")):
            try:
                # The Java 17 launcher on Windows can replace non-ASCII arguments with '?'.
                subprocess.run([*java, test, location.as_uri()], cwd=work, env=env, check=True, timeout=180)
            except (subprocess.SubprocessError, OSError):
                for log in game.rglob("*.log"):
                    print(log.name, log.read_text(encoding="utf-8", errors="replace")[-3000:])
                raise
        print(f"Verified {jar.name} using its embedded CPython and both shipped cores.")


if __name__ == "__main__":
    main()
