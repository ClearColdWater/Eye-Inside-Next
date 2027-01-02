"""Check the Java model, wire parser and live backend connection without starting Minecraft."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "build" / ".eye_inside_next/runtime/backend"
JAVA = ROOT / "StrongholdTrainer/src/main/java/io/github/mjtb49/strongholdtrainer/eyeinside"


def gson_jar():
    homes = [ROOT / "build/gradle-home"]
    if "GRADLE_USER_HOME" in os.environ:
        homes.append(Path(os.environ["GRADLE_USER_HOME"]))
    homes.append(Path.home() / ".gradle")
    for home in homes:
        cache = home / "caches/modules-2/files-2.1/com.google.code.gson/gson"
        jars = [p for p in cache.glob("*/*/*.jar") if p.name == f"gson-{p.parents[1].name}.jar"]
        if jars:
            # Exercise the version in Minecraft 1.16.1 if it is available.
            return min(jars, key=lambda p: (p.name != "gson-2.8.0.jar", p.name))
    raise SystemExit("Gson missing from the Gradle cache. Pass --gson PATH_TO_GSON_JAR.")


def snapshot(session):
    session.begin({"worldSeed": 42, "chunkX": -7, "chunkZ": 9, "config": {"model": {
        "core": "baseline", "max_mean_seconds": .051, "thread_count": 2,
        "repetition_mode": "fixed", "runs_per_observation": 3,
        "cores": {"baseline": {"pilot_rounds": 0}},
    }}})
    result = session.step({"action_frontiers": ["42000000294"]})
    deadline = time.monotonic() + 15
    while result["running"]:
        if time.monotonic() > deadline:
            raise TimeoutError("Baseline did not produce the test observation")
        time.sleep(.02)
        result = session.command("poll", {})
    return result["belief_digest"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gson", type=Path, help="local Gson jar, e.g. gson-2.8.0.jar")
    args = parser.parse_args()
    jar = args.gson or gson_jar()
    if not (RUNTIME.parents[1] / "bundled-cores/baseline/manifest.json").is_file():
        raise SystemExit("Build the local baseline first with python tools/build.py --core baseline")
    sys.path.insert(0, str(RUNTIME))
    from eye_inside.session import Session

    sources = [JAVA / f"{name}.java" for name in (
        "BackendCapabilities", "BackendConnection", "BackendError", "BackendException",
        "BeliefDigest", "EyeInsideBackend", "EyeInsideConfig", "EyeInsideConfigSchema",
        "EyeInsideSession", "ParticleSettings",
    )]
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as classes:
        # Keep javac's zip filesystem inside the build workspace.
        jar = Path(shutil.copyfile(jar, Path(classes) / jar.name))
        subprocess.run(["javac", "--release", "17", "-Xlint:-options", "-encoding", "UTF-8", "-classpath", jar,
                        "-d", classes, *sources, ROOT / "tests/java/ProtocolSmoke.java",
                        ROOT / "tests/java/SessionSmoke.java",
                        JAVA.parent / "map/FloorPlan.java", JAVA.parent / "map/RoomSymbols.java",
                        JAVA.parent / "map/SightSettings.java", JAVA.parent / "map/SightCone.java",
                        JAVA.parent / "map/SightScan.java", ROOT / "tools/sight_lab/SightDeck.java",
                        ROOT / "tests/java/SightSmoke.java",
                        ROOT / "tests/java/FloorPlanSmoke.java"], check=True)
        java = ["java", "-classpath", classes + os.pathsep + str(jar)]
        subprocess.run([*java, "io.github.mjtb49.strongholdtrainer.map.FloorPlanSmoke"], check=True)
        subprocess.run([*java, "-ea", "io.github.mjtb49.strongholdtrainer.map.SightSmoke",
                        str(Path(classes).resolve()), ROOT / "tools/sight_lab/views.txt"], check=True)
        session = Session()
        try:
            fixture = {"caps": session.capabilities(), "digest": snapshot(session)}
            proc = subprocess.run([*java, "ProtocolSmoke"], input=json.dumps(fixture, allow_nan=False),
                                  text=True, encoding="utf-8", stdout=subprocess.PIPE, check=True)
            # Send the Java-generated model and Auto preview back through the real Python parser.
            output = json.loads(proc.stdout)
            session.command("configure", {"config": {"model": output["model"]}})
            if session.settings.overrides != {"multi_steps": 3, "final_particles": 3000}:
                raise AssertionError(session.settings)
            if session.preview(output["preview"])["values"]["final_particles"] != 2550:
                raise AssertionError("Auto preview used the manual value or ignored the budget")
        finally:
            session.close()
        subprocess.run([*java, "SessionSmoke", RUNTIME.parents[1].as_uri()], check=True)
    print(f"Java protocol, settings, migration, native preview and live session passed ({jar.name})")


if __name__ == "__main__":
    main()
