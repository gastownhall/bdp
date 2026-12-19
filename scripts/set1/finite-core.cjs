// Only for the legacy callable reader in the two review checks. Materialize
// finite slots for whole-value validation. The RC7 publisher reads source
// directly and validates item schemas and transport offers separately.
module.exports = function finiteCore(source) {
  return source.replace(/\bseq<(ProjectedResource|ExportRecord)>/g, "[$1]");
};
