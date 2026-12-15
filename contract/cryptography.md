# Cryptography in extension-homa

This page lists every cryptographic algorithm, protocol, key, token and certificate this extension
uses, as of the commit it is in. It is the readable view of the cryptographic bill of materials
(CBOM), [`cbom.cdx.json`](cbom.cdx.json) (CycloneDX 1.6).

- **Facts only.** Whether each item meets a given standard is kept in
  [PQC-Gap-Analysis](https://github.com/Silica-Language-and-Compiler/PQC-Gap-Analysis).
- **Keep it in step.** A change to any item below updates this page and `cbom.cdx.json` in the
  same commit.

<!--
TEMPLATE: This page and cbom.cdx.json are already right for an extension that uses no cryptography
of its own, so leave them alone until it does. When it starts to (a library, an algorithm, a
secure random generator, a key or certificate), do this in the same commit:

1. cbom.cdx.json: add a component to "components", copied from the entry nearest to it, with
   - a "bom-ref" of its own, also added to "dependsOn" at the end of the file
   - an evidence "location" (the file that uses it) and "symbol" (text to find in that file)
   Keep metadata.component.version at "unreleased"; packaging fills it in.
2. This page: add it to the section it belongs in, under the same name, with rows in sections 7
   and 8 when it protects something new. Correct the line below about the extension's own code.
3. Run `python3 -I tools/check_cbom.py`, which CI also runs.

Delete this comment when you are done.
-->

The extension's own code uses no cryptography.

## 1. Libraries

None.

## 2. Protocols

None.

## 3. Algorithms

| Algorithm | Parameters | Where it is used | Source |
|---|---|---|---|
| SHA-256 | | Release checksum | `tools/package.sh` |

## 4. Keys, tokens and identities

None.

## 5. Certificates

None.

## 6. Distribution

| Item | Cryptography | Source |
|---|---|---|
| Release checksum of each zip | SHA-256 checksum file; no signature | `tools/package.sh`, `.github/workflows/release.yml` |

## 7. Owners

| Surface | Owner |
|---|---|
| Release integrity | Not yet named |
| This page and `cbom.cdx.json` | Not yet named |

## 8. Exposure and data lifetime

| Surface | Exposure | What it protects | Data lifetime | Harvest-now-decrypt-later |
|---|---|---|---|---|
| Release checksum | Public | Integrity of a download | Each release, indefinitely | Not applicable; no signature |
