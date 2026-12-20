# GENESIS Studio design notes

## Goals

- Keep character assets and revision history on the user's computer by default.
- Make geometry changes reviewable, measurable, and reversible.
- Preserve source information for measurements and searchable notes.
- Expose optional integrations explicitly, with read-only behavior as the default.

## Current scope

The application supports local asset inspection, geometry and topology analysis, comparisons, limited edits to supported static GLB assets, and Blender-backed revision workflows. It does not provide automatic character generation, automatic rigging, multi-view reconstruction, or guaranteed round-tripping of animation and complex materials.

## Data handling

Model files, local databases, and generated revisions are user data. They are not part of this source repository. Research requests and optional agent integrations may send the query or selected task inputs to their configured services; users should review the data and provider settings before using those features.

## Example classification

- Örnek — Bu sentetik kayıt arama davranışını gösterir; gerçek bir karar değildir.
