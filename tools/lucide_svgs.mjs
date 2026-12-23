// Prints {name: svg} for icons.json, using the lucide-react copy the Electron app ships.
// Usage: node lucide_svgs.mjs <path to apps/desktop>
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const require = createRequire(`${process.argv[2]}/package.json`);
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const lucide = require("lucide-react");
const names = JSON.parse(readFileSync(new URL("icons.json", import.meta.url), "utf8"));
const svgs = names.map((name) => {
  if (!lucide[name]) throw new Error(`lucide-react has no ${name}`);
  return [name, renderToStaticMarkup(createElement(lucide[name]))];
});
console.log(JSON.stringify(Object.fromEntries(svgs)));
