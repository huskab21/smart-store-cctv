// Next.js only serves static files from public/, so copy the plain-HTML demos there before dev/build.
// demo/ and shelf/ stay the source of truth (tests and README point at them); public/demo and public/shelf are generated.
import { cpSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");

for (const name of ["demo", "shelf"]) {
  const dest = join(root, "public", name);
  rmSync(dest, { recursive: true, force: true });
  cpSync(join(root, name), dest, {
    recursive: true,
    // Tests and their data stay out of the site.
    filter: (src) => ![".test.js", ".test-helper.js", "-fixture.json"].some((end) => src.endsWith(end)),
  });
}
