// @vitest-environment node
import { readFileSync } from "node:fs";
import path from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";

describe("SignalCategory", () => {
  it("M7-C1: is a plain string, not a union of string literals", () => {
    const file = path.join(__dirname, "types.ts");
    const source = ts.createSourceFile(file, readFileSync(file, "utf8"), ts.ScriptTarget.Latest, true);
    const alias = source.statements.find(
      (s): s is ts.TypeAliasDeclaration => ts.isTypeAliasDeclaration(s) && s.name.text === "SignalCategory",
    );
    expect(alias).toBeDefined();
    expect(ts.isUnionTypeNode(alias!.type)).toBe(false);
    expect(ts.isLiteralTypeNode(alias!.type)).toBe(false);
    expect(alias!.type.kind).toBe(ts.SyntaxKind.StringKeyword);
  });
});
