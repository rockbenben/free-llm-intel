---
vendor: groq
title: chore: GitHub Terraform: Create/Update .github/workflows/stale.yaml [… · groq/groq-changelog@b64680c · GitHub
original_title: chore: GitHub Terraform: Create/Update .github/workflows/stale.yaml [… · groq/groq-changelog@b64680c · GitHub
url: https://github.com/groq/groq-changelog/commit/b64680cebef49c1392ea94580fd5c99b0ff33271
date: 2025-05-15
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: b21848478f2f
---

### [.github/workflows/stale.yaml](https://github.com/groq/groq-changelog/commit/b64680cebef49c1392ea94580fd5c99b0ff33271#diff-8ed8226600411f044974fddc34a67113e5f1a72e726ffad86676cf8c05186bec)

Lines changed: 1 additions & 0 deletions

```diff
@@ -24,3 +24,4 @@ jobs:
           days-before-pr-stale: 30
           days-before-pr-close: 7
           exempt-pr-labels: "dependencies,security"
+          operations-per-run: 60 # Default is 30
```
