// Node module hooks for testing the extension's TypeScript outside VS Code:
// `vscode` and `vscode-languageclient/node` resolve to the fakes beside this file, a relative import without an
// extension (`./graph`, as tsc writes it) to its .ts file, and a .ts file is compiled
// by the extension's own TypeScript (type-only imports removed, as tsc does).
import { existsSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const TS = new URL('../../editors/vscode/node_modules/typescript/lib/typescript.js', import.meta.url);
let ts;

const FAKE = new URL('./vscode.mjs', import.meta.url).href;
const CLIENT = new URL('./languageclient.mjs', import.meta.url).href;

export async function resolve(specifier, context, next) {
  if (specifier === 'vscode') {
    return { url: FAKE, shortCircuit: true };
  }
  if (specifier === 'vscode-languageclient/node') {
    return { url: CLIENT, shortCircuit: true };
  }
  if ((specifier.startsWith('./') || specifier.startsWith('../')) && !/\.[cm]?[jt]s$/.test(specifier)
      && context.parentURL && context.parentURL.endsWith('.ts')) {
    const url = new URL(specifier + '.ts', context.parentURL);
    if (existsSync(fileURLToPath(url))) {
      return { url: url.href, shortCircuit: true };
    }
  }
  return next(specifier, context);
}

export async function load(url, context, next) {
  if (url.startsWith('file:') && url.endsWith('.ts')) {
    ts = ts ?? createRequire(import.meta.url)(fileURLToPath(TS));
    const out = ts.transpileModule(readFileSync(fileURLToPath(url), 'utf8'), {
      fileName: fileURLToPath(url),
      compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, esModuleInterop: true },
    });
    return { format: 'module', source: out.outputText, shortCircuit: true };
  }
  return next(url, context);
}
