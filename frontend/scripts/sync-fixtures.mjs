import fs from "node:fs";

// Uniquement le checkout du template, jamais remplacer les données d'un projet.
if (fs.existsSync("src/design/project.json.jinja")) {
  if (!fs.existsSync("src/design/project.json")) fs.writeFileSync("src/design/project.json", JSON.stringify({ style: "legacy", version: 1, effects: "essential", content: {}, brief: "" }));
  if (!fs.existsSync("src/landing-manifest.json")) fs.copyFileSync("../../dev-fixtures/landing-manifest.json", "src/landing-manifest.json");
  if (!fs.existsSync("src/theme.css")) fs.writeFileSync("src/theme.css", ':root { --color-primary: #4F46E5; --color-primary-foreground: #fff; --font-family-base: "Inter", system-ui, sans-serif; --font-family-display: "Inter", system-ui, sans-serif; }\n');
}
