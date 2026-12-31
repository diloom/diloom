// A fake of `vscode-languageclient/node`: each client is logged in globalThis.vscodeLog.clients
// (id, name, server and client options, started, stopped); it fails to start when
// globalThis.vscodeState.lspFails is set.
const clients = () => (globalThis.vscodeLog ??= {}).clients ??= [];

export class LanguageClient {
  constructor(id, name, serverOptions, clientOptions) {
    Object.assign(this, { id, name, serverOptions, clientOptions, started: false, stopped: false });
    clients().push(this);
  }
  async start() {
    if (globalThis.vscodeState?.lspFails) { throw new Error('spawn failed'); }
    this.started = true;
  }
  async stop() { this.stopped = true; }
}
