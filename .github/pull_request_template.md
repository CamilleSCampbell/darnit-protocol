## What this changes

## Type
- [ ] Study (`studies/...`)
- [ ] DIP (`dips/...`)
- [ ] Spec, schema or vectors (needs an accepted DIP)
- [ ] Reference code or tools
- [ ] Docs

## Checklist
- [ ] No participant data, rater pseudonyms, audio, free text or clear-text holdout prompts
- [ ] `python3 tools/make_vectors.py` leaves `test-vectors/` unchanged, or the change is part of a DIP
- [ ] `python3 -m unittest discover -s tests` passes
