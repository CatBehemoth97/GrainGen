# Third-party components

The GrainGen source is distributed under the [project MIT license](../LICENSE). The following components retain their own licenses.

## Native engine

- The source tree includes the C++ files and headers used from [Voro++ 0.4.6](https://math.lbl.gov/voro++/download/). Its [BSD-style license](vendor/voro++-0.4.6/LICENSE) accompanies the source and the compiled Windows release.
- The Windows DLL is built with Zig 0.13.0. Notices supplied by the toolchain are included for [Zig](notices/zig.txt), [MinGW-w64](notices/mingw.txt), [libc++](notices/libcxx.txt), [libc++abi](notices/libcxxabi.txt) and [libunwind](notices/libunwind.txt).

## Installed separately

The installer obtains two pinned CPython 3.12 Windows wheels using pip. They are used only by the external process. Their files and license notices stay under `engine/runtime_packages` in the unpacked distribution and the installed copy.

- [CadQuery OCP 7.8.1.1.post1](https://pypi.org/project/cadquery-ocp/7.8.1.1.post1/) includes bindings for [Open CASCADE Technology](https://github.com/Open-Cascade-SAS/OCCT/tree/V7_8_1). See [OCP](https://github.com/CadQuery/OCP) and the [OCCT license](https://dev.opencascade.org/resources/licensing).
- [VTK 9.3.1](https://pypi.org/project/vtk/9.3.1/) supplies shared libraries used by the OCP wheel. See the [VTK source](https://gitlab.kitware.com/vtk/vtk/-/tree/v9.3.1).

Abaqus/CAE, Abaqus/Explicit, CPython, Zig and the CAD wheels are obtained separately. GrainGen is an independent project. Neper is not required.
