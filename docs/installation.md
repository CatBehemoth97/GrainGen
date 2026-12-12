# Installation and verification

## Windows release

Use the Windows x64 ZIP from Releases with standalone CPython 3.12 x64 and Abaqus/CAE 2024. The Python interpreter inside Abaqus is reserved for Abaqus. To check your Python installation, run `py -3.12 -m pip --version`.

1. Compare `Get-FileHash .\GrainGen-0.11.0-windows-x64.zip -Algorithm SHA256` with the matching line in the release's `SHA256SUMS.txt`. Review the scripts before running them.
2. Extract into a writable location outside the plugin directory and close CAE. In PowerShell, open the folder containing `install.ps1`. Run `.\install.ps1`.
3. If local scripts are disabled, the following command requests RemoteSigned for just the new process. Windows may still block unsigned files marked as downloaded. Only use files you trust and follow your organization's policy.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1
```

The installer supports these options.

| Parameter | Purpose |
| --- | --- |
| `-EnginePython` | Full path to standalone CPython 3.12 x64 python.exe |
| `-Destination` | New or existing GrainGen plugin directory. Use a location searched by Abaqus for normal operation. |
| `-Wheelhouse` | Directory with the two verified wheels for offline installation |
| `-Compiler` | Full path to Zig 0.13.0 zig.exe, needed for source builds only |

The default destination is `%USERPROFILE%\abaqus_plugins\GrainGen`. The installer updates files in an existing GrainGen directory. Back up any local changes before updating. A user-specific `engine/runtime.json` is created only at the destination. An existing `VORONOI_ENGINE_PYTHON` environment variable takes precedence over that file. Restart CAE and open **Plug-ins → GrainGen**. Use **File → Run Script** with `examples/create_test_parts.py` for sample geometry.

## Offline CAD dependencies

On a connected Windows x64 machine with CPython 3.12, extract the package and run the following command in its root.

```powershell
py -3.12 -m pip download --only-binary=:all: --no-deps --require-hashes -r engine/cad-requirements.txt -d ..\GrainGen-wheels
```

Transfer the Windows release ZIP and the wheel folder. Extract the ZIP and use `.\install.ps1 -Wheelhouse '..\GrainGen-wheels'` with your local path. The installer uses the supplied wheels without contacting the package index. Both wheels remain separate from the public release.

## Testing

From the repository root, `.\engine\setup.ps1` prepares the external engine and private Python dependencies. Run `py -3.12 -m unittest discover -s tests -v`. The standalone suite covers numerical and geometry validation, preview rendering, regularization, STEP round trips, interface connectivity and status-file parsing. In a source checkout, use `$env:VORONOI_ENGINE_PYTHON = py -3.12 -c "import sys; print(sys.executable)"` if CAE cannot find the correct external Python.

### Licensed CAE checks

Run these from an isolated checkout with a writable `examples/output` and an Abaqus launcher on PATH. The GUI test requires an interactive desktop. Review each JSON report for a passed status, even if the launcher exits successfully.

```powershell
abaqus cae noGUI=tests/abaqus_integration_step.py
abaqus cae guiTester=tests/abaqus_gui_smoke.py noStartupDialog
```

Reports are `examples/output/abaqus_integration_step_report.json` and `examples/output/gui_smoke_report.json`. The [regularization benchmark](../tests/abaqus_regularization.py) also uses Abaqus/Explicit. It writes analysis files in the current folder. Run it in an empty temporary working directory with `GRAINGEN_TEST_ROOT` pointing to the prepared checkout. See the [benchmark instructions in Russian](regularization.md).

## Packaging

Build the DLL with `.\engine\build.ps1` after C++ changes, run the tests, and review the tracked file list. From a Git checkout with all intended files staged or committed, run `py -3.12 tools/package_release.py`. The tool writes two ZIPs and `SHA256SUMS.txt` under `dist`. It includes the compiled DLL only in the Windows ZIP. The source checkout, test output, installed CAD packages and machine-specific settings stay separate. Verify installation from a fresh extraction before publishing.

## Troubleshooting

- **No menu entry** — verify that `grainGen_plugin.py` is directly inside the installed GrainGen directory and restart CAE.
- **Missing DLL or Zig** — use the Windows ZIP, or install the pinned Zig toolchain for a source build.
- **Missing OCP or VTK** — check the external interpreter version and the pip log. Retry in a fresh extraction with the two pinned wheels.
- **No stable increment** — inspect the Data Check message and confirm section assignments, densities, stiffness data and Explicit license availability.
- **Uninstall** — close CAE, preserve any user files, then remove only the installed GrainGen directory. The installer places no packages in Abaqus or global Python.
