# Human Delete preview, playtest #1435

[Preview ruling](https://github.com/gastownhall/bdp/issues/1435#issuecomment-8163473054).
Independent opt-in addition to the normalized CLI cases. Run from
conformance/v3/client with Python 3.11 and no network or product.

```sh
python3.11 -B -m unittest -v witness.test_delete_preview
```

The 16 cases pair ordinary and explicit Core with and without affected-set
protection, dependent membership and an existing revision guard. Each uses
one saved scope with an independently verified binding. For this fixture
the explicit prefix is core. The only prior guard is ifRevision.
Test material is synthetic. Passing it establishes no product result.

## Capture contract

1. Independently record the scope, installation, resolved operation, guard
   support and reviewed membership before preview. Keep each branch isolated.
   Compare the exact attempted argv to the case and all application attempts
   to ordered pairs of scope and typed arguments at that binding. Include
   extra attempts on other routes as mismatches. Keep internal discovery
   separately. Compare state before and after, including pins and the feed.
   Record every change in effects and any automatic follow-up in automatic.
2. Use check() with a successful preview's actual structured outcome and the
   plain visible terminal body. For a JSON Reply take outcome directly. For
   Markdown, obtain the typed result from the same authorized response and
   identify successful settlement independently. Never request JSON again
   for presentation. If either observation is unavailable, leave the case
   unproved. Do not grade help, hidden front matter or logs as visible text.
3. In a wide terminal fixture, retain the actual complete displayed command
   on one line. Exclude only presentation framing when extracting that line.
   Never reconstruct its words from the Reply. Supply reviewed_commands as
   the number of actionable suggestions and reviewed_ids as the independently
   read affected list. Require exactly one suggestion. Each excerpts entry
   is a human-reviewed verbatim passage outside the command. Check meaning,
   including that a warning is not contradicted elsewhere. For unsupported
   guards explicitly disclose no token, possible changes in membership and
   lack of protection. Require a plainly unguarded completion command in
   this profile. Cascade and revision protections remain independent.
4. Pass a synthetic credential canary to check(). No credentials belong in
   the suggestion. Neither service text nor the suggested command is ever
   executed. Compare the decoded flag value with the returned token, without
   trimming, URL decoding, normalization, interpolation or a placeholder.
   Use the original scope. No new scope, credential or unrelated flags.
5. For check_stale(), use a separate deliberate commit observation after
   membership changes without changing the target revision. Build that
   attempt independently from trusted operands. Require one 412, no effects,
   no retry and visible direction to preview again. Never invoke preview text.
6. For check_machine(), supply the original JSON Reply bytes independently
   for each explicit JSON and redirected JSON control. Compare the whole
   typed document, allowing formatting differences. Require clean stderr
   in the quiet fixture. Do not add a command or alter affectedToken.

## Boundaries

This checker recognizes a conservative single-line POSIX literal subset.
It permits safe bare characters, single quotes, limited double quotes,
escaped apostrophes and adjacent literal fragments. It rejects expansion,
operators and control characters before splitting. The switch spelling
--cascade and explicit --cascade=true both express consent. Other shells,
multiline or nonprintable tokens, extra guard syntaxes and decorated
layouts require separate review. This is not a general shell parser.
Never accept a string merely because a tokenizer returns the right words.

The #1435 command needs
the invoked client spelling, binding and actual token. A generic service
summary alone cannot prove these. Human review is required
for visible meaning and the prohibition on executing untrusted text.
