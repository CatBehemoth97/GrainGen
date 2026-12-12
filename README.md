# GrainGen

**Geometric grain partitions and cohesive interfaces for Abaqus/CAE.** GrainGen fits weighted Voronoi (Laguerre) diagrams to target grain sizes and shapes in 2D and 3D. You choose the finite element mesh in Abaqus, then insert zero-thickness cohesive elements on selected interfaces.

[Русское руководство](docs/README.ru.md) · [Installation](#install-on-windows) · [Build from source](#build-from-source) · [Release notes](CHANGELOG.md)

| 2D planar grains | 3D solid grains |
|:---:|:---:|
| ![Planar 100-grain sample](docs/preview-2d.png) | ![Solid 100-grain sample](docs/preview-3d.png) |

Both previews were rendered by GrainGen with 100 grains, a lognormal diameter distribution and seed 42.

## Install on Windows

Tested with **Abaqus/CAE 2024**, **Windows x64** and standalone **CPython 3.12 x64** with pip. Abaqus/Explicit and a solver license are needed only for the optional stable time increment check.

1. Install [Python 3.12 for Windows](https://www.python.org/downloads/windows/) with pip and the Python launcher.
2. In GitHub Releases, choose **GrainGen-0.11.0-windows-x64.zip**. Extract it to a writable folder outside `abaqus_plugins`. The Windows archive includes the compiled engine. GitHub's automatic source archives require [Zig](#build-from-source).
3. Close Abaqus/CAE. Open PowerShell in the extracted folder containing `install.ps1` and run the command below.

```powershell
.\install.ps1
```

The installer obtains about 104 MB of hash-verified CAD wheels on the first run. It stores them locally and copies the plugin to `%USERPROFILE%\abaqus_plugins\GrainGen`. Dependencies stay outside Abaqus Python and your global Python packages. Allow about 1 GB of free space. Reopen CAE and select **Plug-ins → GrainGen**.

If Python is installed elsewhere, pass `-EnginePython 'C:\Python312\python.exe'` with your actual path. For restricted networks, see [offline installation](docs/installation.md). Keep your own models and outputs outside the plugin folder.

## First model

1. In CAE, use **File → Run Script** with [examples/create_test_parts.py](examples/create_test_parts.py). It creates the model **VoronoiDemo** with **Rectangle** and **Block**.
2. Open **Generate grains**. Choose **Block**, **3D**, 20 grains and seed 42. Keep **Create a copy** and grain sets enabled.
3. Set equivalent diameter and sphericity in **Morphology**. The live sample uses a quick 100-grain fit. Select **Preview selected Part** to compute your actual settings on the selected shape.
4. Review **Regularization**, then click **Create grains**. Compare the diagram before and after fitting with the final CAD geometry in the summary.
5. Mesh the new Part in Abaqus. To insert interfaces, open **Cohesive mesh** and choose the meshed Part. Use grain boundaries, all interior facets or selected interface node sets. The result is a separate orphan mesh Part.

### Geometry and quality

- **2D** supports a single planar polygonal face in the XY plane at Z = 0. Use a simple boundary without holes. **3D** supports an unmeshed solid including curved and nonconvex shapes. Cropping a covering box may remove grains or split them into fragments.
- **Regularization** adjusts sites and weights and attempts single or paired short-edge collapses. It checks edge lengths, face areas, widths and aspect ratios. The default per-grain area or volume change limit is 2%. For cropped solids the limit is applied separately to the covering diagram and subsequent CAD repair. The summary records residuals and unavailable face measurements.
- **Exports** include CSV, JSON, a diagnostic log and geometry output depending on the workflow. Use a writable output prefix. Leave it empty to skip optional geometry exports.

### Cohesive elements and Explicit

Use a conforming linear mesh. Supported families include CPE/CPS triangles and quadrilaterals, C3D4, C3D6 and C3D8 variants. Interfaces use COH2D4, COH3D6 or COH3D8. See [supported element types](core/cohesive.py).

For the optional Abaqus/Explicit Data Check, assign solid sections across the source mesh and select a traction-separation section. Supply the required densities and stiffnesses. The report lists the initial stable time increment in model time units and critical elements for an isolated Part. Check your final assembly separately. Contacts, mass scaling and deformation can change the increment.

[Recorded verification cases](examples/output/regularization_verification.json) include before/after geometry and a matched mesh-settings comparison. Results depend on geometry, seed, material properties and meshing.

## Build from source

Use [Zig 0.13.0 for Windows x86_64](https://ziglang.org/download/0.13.0/zig-windows-x86_64-0.13.0.zip) and CPython 3.12 x64. With `zig.exe` on PATH, run the following from the source root.

```powershell
.\engine\setup.ps1
py -3.12 -m unittest discover -s tests -v
py -3.12 examples\standalone.py
.\install.ps1
```

Setup builds the DLL if absent. To rebuild after modifying C++ code use `.\engine\build.ps1`. Both scripts accept `-Compiler` with the full path to zig.exe. The [standalone example](examples/standalone.py) also runs without Abaqus, Zig or CAD dependencies on the pure Python engine.

See [installation and verification](docs/installation.md) for CAE tests and release packaging. GitHub Actions covers the Windows standalone suite. Licensed CAE and solver tests run separately.

## License

GrainGen is released under the [MIT license](LICENSE). See [third-party notices](engine/THIRD_PARTY.md) for Voro++, build runtime components and external CAD dependencies.
