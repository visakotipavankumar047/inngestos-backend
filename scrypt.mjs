import { scryptSync } from "node:crypto";

export function derivePassword(password, salt) {
  // A string crosses the Pyodide boundary without exposing a Node Buffer.
  return scryptSync(password, salt, 64, { N: 16384, r: 8, p: 1 }).toString("hex");
}
