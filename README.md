# Eye Inside Next

Aims to be a comprehensive toolkit for exploring the optimal strategy navigating a Minecraft stronghold.

Currently includes
- A [Python API](docs/python-api.md) for [Eye Belief Reforged](https://github.com/ClearColdWater/Eye-Belief-Reforged).
- A fork of the [StrongholdTrainer](https://github.com/mjtb49/StrongholdTrainer) mod to support a Python backend and show advanced statistics.

## Requirements

The [StrongholdTrainer](https://github.com/mjtb49/StrongholdTrainer) fork requires Minecraft Java 1.16.1, Fabric and 64-bit Java 17 or later.

To install, just put [the JAR for your platform](https://github.com/ClearColdWater/Eye-Inside-Next/releases/latest) in the instance’s `mods/` folder. 

The JAR contains the required Python runtime and particle filter.

For the standalone Python API, install [the wheel for your platform](https://github.com/ClearColdWater/Eye-Inside-Next/releases/latest) with 64-bit CPython 3.11 using `python -m pip install path/to/file.whl`. 
Import with `import eye_inside`.

## Build

[Build from source](docs/build.md)

## License

Eye Inside Next is released under the [MIT License](LICENSE).
