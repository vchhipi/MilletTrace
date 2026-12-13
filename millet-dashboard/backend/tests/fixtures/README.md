# Fabric response fixtures

Two kinds of fixture. Do not mix them up.

- `live/`: captured from the live Fabric test network on 2026-12-12 by the project owner
  (read-only queries). See `live/manifest.json` for the provenance and exact commands. These are
  the ground truth for the batch B-RAW-001 and for the missing-batch error text.
- `source_derived/`: written from the shapes in `chaincode/index.js` and the peer CLI output
  pattern. NOT captured from the network. Values such as `Finger millet`, `Karnataka`, `FPO-A`
  are illustrative. They are used only to exercise code paths that the live data does not reach
  (for example, a populated quality history, and the commit-line format).

Known differences between the two (the live data is authoritative):
- Live crop is lowercase `finger millet`; origin `Koraput`; owner `CoopA`.
- Live B-RAW-001 has one committed version and no quality events, so the populated
  `GetQualityHistory` shape is still source-derived only.
- The live chaincode commit line for an invoke has NOT been captured yet. The `invoke_valid`
  fixture is source-derived.
