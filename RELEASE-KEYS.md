# Release integrity and verification

AlphaMorph Research releases (r0, r1, r2, r3, r8, r9, r10, r10.1, r10.2) are published **without a cryptographic signature**. Their integrity rests on published hashes:

- `releases/<tag>/EXPORT-MANIFEST.json` lists the SHA-256 of every file of that release and its tree hash (`releases/r0/` is kept as the historical record of r0; `tools/verify_release.py` checks the newest manifest by default, and an older release verifies only on its own tag, e.g. `git checkout r0`). A manifest lists every file of its release **except itself**, because a file cannot contain its own hash. A release tree therefore has one more file than its manifest lists (for example, r10.2: 554 files in the tree, 553 in `releases/r10.2/EXPORT-MANIFEST.json`; r10.1: 552 and 551; r10: 548 and 547; r9: 313 and 312; r8: 210 and 209; r3: 181 and 180; r2: 152 and 151), and the tree hash is computed over the listed files only (`tree_hash_definition` in the manifest).
- Release names: r0-r3, r8, r9 and r10 are published research releases, and r10.1 and r10.2 are maintenance releases of r10 (`rN.M`); the names r4-r7 are reserved for a separate real-market series that has not been released, so no tag r4-r7 exists, r8 is one commit directly on top of r3, r9 is one commit directly on top of r8, r10 is one commit directly on top of r9, r10.1 is one commit directly on top of r10, and r10.2 is one commit directly on top of r10.1. `releases/r10.2/EXPORT-MANIFEST.json` names r10.1 as its `previous_release`, `releases/r10.1/EXPORT-MANIFEST.json` names r10, `releases/r10/EXPORT-MANIFEST.json` names r9, `releases/r9/EXPORT-MANIFEST.json` names r8 as its `previous_release` and `releases/r8/EXPORT-MANIFEST.json` names r3 (tag, commit, tree hash, tarball SHA-256).
- The git commit id, the tree hash and the SHA-256 of the release tarball are published on every distribution channel that carries the release (for r0-r10: the Twigpine git repository and the Hugging Face release archive). The tarball is `git archive --format=tar.gz --prefix=alphamorph-research/ <tag>`.

1. **Verify a copy.** Run `python3 tools/verify_release.py`. Expected output: `problems: 0` and the announced tree hash. For a git copy, also check that `git rev-parse HEAD` equals the announced commit id.
2. **Compare channels.** The commit id, tree hash and tarball SHA-256 must be identical on every channel. If they differ, do not trust either copy until the difference is explained.
3. **What this proves and what it does not.**
   - It proves that the files match the manifest, and that the copies are identical to each other and to the hashes you recorded.
   - It does **not** prove who published them. Anyone who controls every distribution channel could publish a different tree with its own consistent manifest.
   - Hashes recorded independently at publication time, for example by a reader or an archive, are the strongest check available for this release.
4. **Corrections.** Published releases are not rewritten. A correction is a new release whose manifest names the tree hash it supersedes.

`tools/verify_release.py` can also check an SSH signature over the manifest (`--allowed-signers`, `--sig`). This release does not use that option. If a later release is signed, its public key will be announced on every distribution channel.
