# Optional MCP connection

GENESIS Studio includes an optional local stdio MCP server. It does not open a network port.

## Configure a client

Use the Python installation that has the project dependencies. Replace the example project path with the actual location on your computer:

```json
{
  "command": "python",
  "args": [
    "-B",
    "C:\\path\\to\\GENESIS-Studio\\agent_mcp.py"
  ]
}
```

The server exposes read-only tools by default. To enable the write tools, add `"--write"` to `args`. Write calls can modify local project state and create revisions; only enable them for a client and project you trust.

Start GENESIS Studio before connecting if a tool needs access to its local history or library. The MCP client starts `agent_mcp.py` as a child process and communicates over standard input/output.

## Data handling

The MCP server does not accept arbitrary shell commands or expose a network listener. A connected AI client may process tool results according to that client's own data-handling practices. Review the client's sharing settings before connecting it to private assets or notes.
