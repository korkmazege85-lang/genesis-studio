# Working with character assets

The character workspace is intended for local inspection of assets you own or are authorized to use. It starts with an empty library; no character models or project databases are included in this repository.

## Add an asset

1. Start GENESIS Studio and open the character library.
2. Add a GLB file as a reference or a Blender project as an editable project.
3. Keep the original file unchanged and work from a copy when experimenting.

Large files may take time to inspect. The app creates local previews and stores analysis results in `studio/`.

## Inspect and compare

Use the character views to inspect geometry, topology, materials, animation data, and supported skin-weight information. Surface comparisons and point-level measurements are meaningful only when the compared data has compatible structure; the UI does not infer artistic quality or anatomical correspondence.

## Edit limitations

Editing is limited to supported static GLB geometry. Animation, rigging, modifiers, and complex shader graphs are not guaranteed to round-trip. Blender-backed workflows require a separate Blender installation. Review the generated result and retain a backup of the source asset.
