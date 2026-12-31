# Specs read by any agent: design notes

`diloom mcp` (`diloom/mcp_server.py`) serves the Model Context Protocol over
stdio: JSON-RPC, one message per line, with no dependency (the protocol needs
only `initialize`, `ping`, `tools/list` and `tools/call`). It is the language
server's twin for agents, and reads `openspec/graph.json` through
`graph_query.GraphView`, reloaded when the file changes.

    claude mcp add diloom -- diloom mcp --repo /path/to/project

- `connectors.agents.001`: the tools `requirement` (statement, scenarios,
  code, tests, validation by product), `file` (the requirements whose code
  or tests are in the file, with their statements and tests), `product`
  (vision, objectives, each with its indicators), `untested` and `journeys`.
  Each answer is JSON, as text and as structured content.
- `connectors.agents.002`: every tool is annotated read-only and none writes
  a file. A tool the server does not have (`edit_requirement`, `reword`...)
  is answered as an error saying nothing was changed and how to propose the
  change: edit the spec in a branch and open a change request for the
  product owner.
