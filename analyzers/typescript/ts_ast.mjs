import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

function loadTypeScript(tsPath) {
  if (tsPath && fs.existsSync(tsPath)) {
    return require(tsPath);
  }
  return require("typescript");
}

function getLine(sf, pos) {
  return sf.getLineAndCharacterOfPosition(pos).line + 1;
}

function hasExportModifier(node, ts) {
  if (!node.modifiers) return false;
  return node.modifiers.some((m) => m.kind === ts.SyntaxKind.ExportKeyword);
}

function collectCalls(node, ts, out) {
  function visit(child) {
    if (ts.isCallExpression(child)) {
      const expr = child.expression;
      if (ts.isIdentifier(expr)) {
        out.push({ callee: expr.text, line: getLine(child.getSourceFile(), child.getStart()) });
      } else if (ts.isPropertyAccessExpression(expr)) {
        out.push({ callee: expr.name.text, line: getLine(child.getSourceFile(), child.getStart()) });
      }
    }
    ts.forEachChild(child, visit);
  }
  ts.forEachChild(node, visit);
}

function parseFile(ts, rootDir, relPath) {
  const fullPath = path.join(rootDir, relPath);
  const content = fs.readFileSync(fullPath, "utf-8");
  const scriptKind = relPath.endsWith(".tsx")
    ? ts.ScriptKind.TSX
    : relPath.endsWith(".jsx")
    ? ts.ScriptKind.JSX
    : relPath.endsWith(".ts")
    ? ts.ScriptKind.TS
    : ts.ScriptKind.JS;

  const sf = ts.createSourceFile(relPath, content, ts.ScriptTarget.Latest, true, scriptKind);
  const lines = content.split(/\r?\n/).length;

  const imports = [];
  const exportsList = [];
  const classes = [];
  const interfaces = [];
  const types = [];
  const functions = [];
  const calls = [];

  function visitTop(node) {
    if (ts.isImportDeclaration(node) && ts.isStringLiteral(node.moduleSpecifier)) {
      const modName = node.moduleSpecifier.text;
      const syms = [];
      if (node.importClause?.name) syms.push(node.importClause.name.text);
      if (node.importClause?.namedBindings) {
        if (ts.isNamedImports(node.importClause.namedBindings)) {
          for (const el of node.importClause.namedBindings.elements) {
            syms.push(el.name.text);
          }
        } else if (ts.isNamespaceImport(node.importClause.namedBindings)) {
          syms.push(node.importClause.namedBindings.name.text);
        }
      }
      imports.push({ module: modName, symbols: syms, line: getLine(sf, node.getStart()) });
    } else if (ts.isExportDeclaration(node)) {
      if (node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
        exportsList.push(node.moduleSpecifier.text);
      }
    } else if (ts.isFunctionDeclaration(node) && node.name) {
      const fnName = node.name.text;
      const exported = hasExportModifier(node, ts);
      if (exported) exportsList.push(fnName);
      const params = node.parameters.map((p) => p.getText(sf));
      const ret = node.type ? ` => ${node.type.getText(sf)}` : "";
      const fnCalls = [];
      collectCalls(node, ts, fnCalls);
      for (const c of fnCalls) calls.push({ caller: fnName, ...c });
      functions.push({
        name: fnName,
        signature: `function ${fnName}(${params.join(", ")})${ret}`,
        line_start: getLine(sf, node.getStart()),
        line_end: getLine(sf, node.getEnd()),
        is_exported: exported,
      });
    } else if (ts.isClassDeclaration(node) && node.name) {
      const clsName = node.name.text;
      const exported = hasExportModifier(node, ts);
      if (exported) exportsList.push(clsName);
      const bases = [];
      if (node.heritageClauses) {
        for (const hc of node.heritageClauses) {
          for (const t of hc.types) {
            bases.push(t.expression.getText(sf));
          }
        }
      }
      const methods = [];
      for (const member of node.members) {
        if (ts.isMethodDeclaration(member) && member.name) {
          const mName = member.name.getText(sf);
          const params = member.parameters.map((p) => p.getText(sf));
          const mCalls = [];
          collectCalls(member, ts, mCalls);
          for (const c of mCalls) calls.push({ caller: `${clsName}.${mName}`, ...c });
          methods.push({
            name: mName,
            signature: `${mName}(${params.join(", ")})`,
            line_start: getLine(sf, member.getStart()),
            line_end: getLine(sf, member.getEnd()),
          });
        }
      }
      classes.push({
        name: clsName,
        bases,
        methods,
        line_start: getLine(sf, node.getStart()),
        line_end: getLine(sf, node.getEnd()),
        is_exported: exported,
      });
    } else if (ts.isInterfaceDeclaration(node)) {
      const name = node.name.text;
      const exported = hasExportModifier(node, ts);
      if (exported) exportsList.push(name);
      interfaces.push({
        name,
        line_start: getLine(sf, node.getStart()),
        line_end: getLine(sf, node.getEnd()),
        is_exported: exported,
      });
    } else if (ts.isTypeAliasDeclaration(node)) {
      const name = node.name.text;
      const exported = hasExportModifier(node, ts);
      if (exported) exportsList.push(name);
      types.push({
        name,
        line_start: getLine(sf, node.getStart()),
        line_end: getLine(sf, node.getEnd()),
        is_exported: exported,
      });
    } else if (ts.isVariableStatement(node)) {
      const exported = hasExportModifier(node, ts);
      for (const decl of node.declarationList.declarations) {
        if (ts.isIdentifier(decl.name) && decl.initializer) {
          if (ts.isArrowFunction(decl.initializer) || ts.isFunctionExpression(decl.initializer)) {
            const fnName = decl.name.text;
            if (exported) exportsList.push(fnName);
            const params = decl.initializer.parameters.map((p) => p.getText(sf));
            const fnCalls = [];
            collectCalls(decl.initializer, ts, fnCalls);
            for (const c of fnCalls) calls.push({ caller: fnName, ...c });
            functions.push({
              name: fnName,
              signature: `const ${fnName} = (${params.join(", ")}) => ...`,
              line_start: getLine(sf, decl.getStart()),
              line_end: getLine(sf, decl.getEnd()),
              is_exported: exported,
            });
          }
        }
      }
    }
  }

  ts.forEachChild(sf, visitTop);

  return {
    file: relPath,
    lines,
    imports,
    exports: exportsList,
    classes,
    interfaces,
    types,
    functions,
    calls,
  };
}

const rawInput = fs.readFileSync(0, "utf-8");
const input = JSON.parse(rawInput);
const ts = loadTypeScript(input.tsPath);
const results = [];
const errors = [];

for (const relPath of input.files || []) {
  try {
    results.push(parseFile(ts, input.rootDir, relPath));
  } catch (err) {
    errors.push(`${relPath}: ${err.message}`);
  }
}

process.stdout.write(JSON.stringify({ results, errors }));
