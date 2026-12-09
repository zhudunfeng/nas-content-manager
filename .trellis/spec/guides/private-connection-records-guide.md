# Private Connection Records Guide

Use this checklist when writing PRDs, research, deployment instructions, verification evidence, session journals, archive summaries or Git commit and PR descriptions.

## Store local connection values

- Keep the actual Instabox SSH host, port and username only in `.trellis/local/instabox-connection.md`. Explain every parameter in Chinese; do not copy private keys or passwords into the file.
- `.trellis/.gitignore` excludes `/local/`. Create private records only after the ignore rule exists, and never force-add them, attach their contents to a PR, or include them in deployment uploads.
- Versioned records may reference the local file path and the SSH alias `instabox`. Other checkouts will not contain the private file; obtain the connection configuration from the authorized operator without adding real values to versioned documents.

## Write reusable instructions

- Use `ssh instabox` for login and `ssh -N -L 19117:127.0.0.1:19117 instabox` for a tunnel. The local SSH configuration resolves the actual connection values.
- In examples of a manual connection schema, use anonymous values such as `<ssh-user>@<ssh-host>` and an illustrative port unrelated to the private record.
- Preserve deployment paths, acceptance evidence and unresolved work. Replace identifying connection values without turning historical checks into new remote acceptance claims.
- Keep real host/user values out of PRDs, summaries, research, evidence, journal entries, log excerpts, commit bodies and PR descriptions. Refer to the alias and private record instead.

## Verify before committing or uploading

- Scan tracked and unignored new text files for the private record's actual host and username; print only matching paths and counts. Scan staged content separately so an older staged copy cannot restore removed values.
- Run `git check-ignore -v .trellis/local/instabox-connection.md` and confirm `git ls-files -- .trellis/local/instabox-connection.md` is empty. Ignore rules do not remove an already tracked file from the index.
- Review commit and PR descriptions without pasting private connection values into verification output. A clean working tree does not remove old file contents from Git history; report historical exposure separately, and do not rewrite history or force-push as part of ordinary record cleanup.

See [Archive Retrospective Guide](./archive-retrospective-guide.md) for the evidence that must survive task archival.
