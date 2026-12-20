# GENESIS Studio

**A local-first workspace for inspecting and making controlled revisions to 3D character assets.**

GENESIS Studio is an early-stage Windows application built around Blender. It provides a local library, geometry and topology inspection, side-by-side comparisons, revision history, and optional MCP tools for an AI client.

## Features

- Inspect GLB and Blender project assets, geometry, topology, materials, animation data, and skin weights.
- Compare compatible surfaces and review measurements in a browser-based 3D view.
- Make limited edits to supported static GLB geometry and keep revisions in a local history.
- Search the project blueprint, local notes, and measurements with SQLite FTS5.
- Optionally connect an MCP client using a local stdio process.

This is not a full character-generation, automatic-rigging, or multi-view reconstruction system. GLB editing is limited to supported static assets; animation, modifiers, and complex materials are not fully preserved by every workflow.

## Screenshots and sample model

The screenshots show GENESIS Studio running with its Iris scene and an AI-generated character model:

![GENESIS Studio running with the Iris scene](assets/screenshots/iris-workspace.png)

![AI-generated character model from nine views](assets/screenshots/ayra-views.png)

The full render is in `assets/renders/ayra.png`. An editable Blender sample is available at [`assets/models/ayra.blend`](assets/models/ayra.blend). These are AI-generated project assets; no downloaded third-party character model is included. See [ASSETS.md](ASSETS.md) for details.

## Requirements

- Windows 10 or later
- Python 3.14 with NumPy 2.5 or later
- Blender 5.1.x for Blender-backed operations
- Chrome or Edge with WebGL 2
- Node.js 18 or later only when rebuilding the bundled web interface

Install Blender separately. If Blender is not on `PATH` or in its standard Windows install location, set `GENESIS_BLENDER` to the full path of `blender.exe`.

## Run

From the project directory, install Python dependencies and start the application:

```powershell
py -3.14 -m pip install -r requirements.txt
python -B -X utf8 studio.py
```

Alternatively, double-click `Start.pyw` or `GENESIS.cmd` after installing the dependencies into the Python installation used by the launcher.

The app serves its interface locally and opens it in Chrome or Edge. It stores its library, revisions, and notes under `studio/`; those files are intentionally excluded from version control. Add your own GLB or Blender files from inside the app.

## Tests

Run the standard-library test suite from the project directory:

```powershell
python -B -X utf8 -m unittest discover -s tests -v
```

## Rebuild the web bundles

The checked-in `web/app.js` and `web/lab.js` bundles let the app run without Node.js. To rebuild them after editing the web sources:

```powershell
Set-Location web
npm.cmd ci
npx.cmd esbuild lab_source.js --bundle --minify --outfile=lab.js
npx.cmd esbuild source.js --bundle --minify --outfile=app.js
```

Third-party bundle licenses are included in `web/`.

## Privacy and safe use

- Private models, databases, snapshots, logs, and generated media should stay out of public commits. Only the demo assets listed in [ASSETS.md](ASSETS.md) are included; `.gitignore` excludes local state and common 3D asset formats by default.
- The optional research feature makes outbound requests when used. The optional agent bridge sends only the task and files selected for that task to the configured provider. Review data before using either feature.
- The MCP server uses stdio and does not open a network port. Its default tools are read-only; enabling write tools can create local revisions.
- Only import files you trust. Keep backups before editing valuable assets.

## License

This project is licensed under the MIT License. See `LICENSE`.
