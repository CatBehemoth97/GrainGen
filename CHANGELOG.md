# Changelog

## 0.11.0 — 2026-12-12

- Replaced the Face Quality controls with Regularization. Relative and absolute thresholds cover short edges and small, narrow or elongated faces.
- Added constrained single and paired edge collapse with geometry checks, per-grain change limits and guarded CAD repair on copies.
- Added a comparison of the original diagram, adjusted diagram and final CAD geometry.
- Kept the automatic 100-grain sample and added full fitting to the selected Part preview. Native cropping and repair can affect the final result.
- Added a Windows release installer with pinned CAD wheels, a source build script and standalone Windows tests.

## 0.10.1

- Separated grain generation from meshing. Users choose their mesh in Abaqus before adding cohesive elements.
- Added the on-demand Part preview and optional initial stable time increment report from Abaqus/Explicit Data Check.
