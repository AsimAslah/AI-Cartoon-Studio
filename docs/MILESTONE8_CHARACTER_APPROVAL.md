# Milestone 8 — Character approval foundation

This increment adds deterministic character-reference and manual-review contracts. It does not enable remote inference and does not claim guaranteed character consistency or lip-sync.

## Versioned reference metadata

Character reference schema `1.1` records whether the subject is human, cartoon, or anthropomorphic, plus approved facial features, clothing/accessories, colors, and body proportions. Existing schema `1.0` records remain readable with explicit defaults. Unknown versions are rejected.

Updating reference traits increments the record revision. Older approvals remain in the audit history but cannot approve media against a newer revision.

## Explicit media approval

Generated or externally imported MP4 clips can be reviewed against a character reference. A review records separate checks for facial features, clothing, colors, body proportions, and preservation of the original imported file. The result is approved only when every check passes.

Timeline clips may carry a character reference ID and approval ID only as a pair. Project save, reopen, and export validation require that the approval:

- belongs to the referenced character;
- matches the assigned media UUID;
- passed every manual check; and
- targets the current character-reference revision.

This keeps approved externally generated clips available to the existing timeline without modifying their originals. It does not assert that a model will reproduce the same character in future generations.

## Lip-sync boundary

The existing Malayalam upload path continues to preserve uploaded bytes in canonical UUID directories. No lip-sync provider is enabled by this increment. Audio attachment, remuxing, format validation, test doubles, and a manual checkbox are not called lip-sync.

Real provider output still requires a reviewed CPU-compatible or explicitly approved remote provider, independent MP4/FFprobe validation, visible mouth synchronization, and manual approval. Anthropomorphic animal support remains experimental until demonstrated on the target character.

## Compatibility

- Windows 11 and Python 3.10 remain supported.
- No CUDA, paid API, model weights, or remote media transfer is introduced.
- Original media is preserved in UUID-backed local stores.
- Character writes remain atomic and schema versions remain explicit.
