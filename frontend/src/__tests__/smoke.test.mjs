import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_SRC = path.resolve(__dirname, "..");

test("all 10 workspace views are wired in App.tsx", () => {
  const appSource = fs.readFileSync(path.join(FRONTEND_SRC, "App.tsx"), "utf-8");
  const expectedTabs = [
    "overview",
    "repositories",
    "tutor",
    "architecture",
    "studio",
    "solutions",
    "validation",
    "benchmarks",
    "history",
    "settings",
  ];
  for (const tab of expectedTabs) {
    assert.match(appSource, new RegExp(`["']${tab}["']`), `Missing workspace tab: ${tab}`);
  }
});

test("Apple-inspired palette discipline has no neon green or purple gradients", () => {
  const css = fs.readFileSync(path.join(FRONTEND_SRC, "styles.css"), "utf-8");
  assert.doesNotMatch(css, /#00ff00|#39ff14|purple/i);
  assert.match(css, /#FFFFFF/i);
  assert.match(css, /#0071E3/i);
});

test("TutorView and ArchitectureView render strict citation and confidence labels", () => {
  const tutor = fs.readFileSync(path.join(FRONTEND_SRC, "components", "TutorView.tsx"), "utf-8");
  const arch = fs.readFileSync(path.join(FRONTEND_SRC, "components", "ArchitectureView.tsx"), "utf-8");
  assert.match(tutor, /verified_facts/);
  assert.match(tutor, /Teach Me This Repository/);
  assert.match(arch, /verified/);
  assert.match(arch, /inferred/);
});
