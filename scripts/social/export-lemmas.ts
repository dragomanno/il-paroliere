// Il Paroliere — export the file-based lemma seed source as JSON (stdout).
// Used by scripts/social/plan.py. Offline tooling only. License: MIT
import { allLemmas } from "../../src/content/lemmas/static";

const out = allLemmas.map((l) => ({
  slug: l.slug,
  lemma: l.lemma,
  partOfSpeech: l.partOfSpeech,
  gender: l.gender ?? "",
  domains: l.domains ?? [],
  definition: l.definition,
  shortDefinition: l.shortDefinition,
}));
process.stdout.write(JSON.stringify(out));
