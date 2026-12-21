# Research: OCI recycle write failure and scoped mount repair

- Query: Explain the reported comic/video recycle storage error, identify a minimal deployment repair, and design a permission probe that does not move real media or create database records.
- Scope: internal code/contracts and parent-collected OCI evidence; no remote action or product edit by this researcher.
- Date: 2026-12-19, Asia/Shanghai.

## Findings

### Files found

| Path | Purpose |
| --- | --- |
| `internal/app/recycle_paths.go:14,30` | Reserved recycle directory and safe storage-error text. |
| `internal/app/recycle_paths.go:45–61` | Physical bind-alias containment and mount-point rejection. |
| `internal/app/recycle_paths.go:65–132` | Derives indexed source paths and preserves publication/protected-root admission. |
| `internal/app/recycle_paths.go:214–244` | Creates and validates a private same-parent recycle directory. |
| `internal/app/recycle.go:112–220` | Validates the original entity, creates the bin, persists intent and performs/reconciles the move. |
| `internal/app/recycle_files_linux.go:22–25` | Uses `renameat2(..., RENAME_NOREPLACE)` with directory handles; no copy fallback. |
| `internal/app/recycle_api.go:127–138` | Maps the storage error and expected conflicts to409 without exposing OS paths. |
| `internal/app/jobs.go:222–350,473–495` | Scanner does not universally skip hidden names; image-name detection can identify a flat comic without decoding it. |
| `compose.collection.yaml:7–11` | Base parent/complete mounts and default `COLLECTION_ACCESS_MODE=ro`. |
| `deploy/compose.instabox.yaml:16–21` | Existing explicit physical complete-subtree bind and configurable access mode. |
| `.runtime/deploy/oracle-20261212/compose.host.yaml:16–21` | Historical OCI generator hardcodes the real complete subtree as read-only. |
| `.trellis/tasks/archive/2026-12/12-12-oracle-auto-compose/research/deployment-inventory.md:38` | Documents the necessary physical-subtree bind correction for OCI. |
| `.trellis/tasks/archive/2026-12/12-19-oci-recycle-write/before.json` | Parent-collected current OCI mount, UID, library and parent-permission evidence. |
| `.trellis/tasks/archive/2026-12/12-11-recycle-write-fix/{prd,summary,acceptance}.md` | Historical Instabox repair and explicit limits; not new OCI evidence. |

### Why this exact error occurs

`recycleMove` first reads the indexed path, checks original file/directory identity, validates page manifests and rejects unsafe/unpublished/protected content. It then calls `recycleBinRoot(parent, mounts, true)` before inserting `moving` or updating managed-removal facts. Failure to create/open the bin logs `无法创建或打开媒体回收目录` and returns the fixed `errRecycleStorage` text. A failed physical rename later logs `媒体移入系统回收站失败` and returns the same text after reconciliation. Therefore the visible text alone cannot distinguish read-only mount, host permissions or another filesystem failure; logs and actual mounts must decide the case.

The bin is `.qiku-recycle-bin` directly under the source parent, private0700, must not be a link or independent mount, and is tied to persisted directory/entity identities. The Linux implementation uses same-volume no-overwrite `renameat2`; a copy-based workaround or disabling these gates would change its correctness contract. The reported storage text is an expected409 response, not a reason to change the UI/API status mapping.

### Current evidence and root-cause boundary

The parent has now collected `before.json` for this task. It records the running NAS account as1000:1000, the intended current image, `/collection` read-only, and the real host `collection/data/complete` bind at `/collection/complete` also read-only. It records no `COLLECTION_ACCESS_MODE` in the environment and the effective machine overlay hardcoding the complete mount to`:ro`. Comic and acquired-video libraries point to `/collection/complete`; uploaded media uses separate writable `/uploads` roots. It also enumerates132 affected media parents, with representative rows owned1000:1000 and mode0700. These are parent-produced live observations, not assertions based only on the older Instabox task.

This combination supports a deployment mount-mode repair: the NAS account already owns the affected parents, but the operating system mount denies its writes. The parent should retain the actual error-category evidence (`read-only file system` versus permission denial) and summarize all132 rows rather than assuming the representative rows cover every parent. No product source or image rebuild is required if this remains the complete live diagnosis.

### Minimal repair and Compose precedence

Preserve the default read-only policy in tracked base templates. Update the **effective OCI machine bind** to make the intended real complete subtree writable, keeping its host source and destination unchanged. A maintainable form is:

```yaml
# 已发布采集完成子树单独受控；默认只读，显式rw才允许同卷回收及恢复。
- /opt/nas-content-manager/collection/data/complete:/collection/complete:${COLLECTION_ACCESS_MODE:-ro}
```

Then add a Chinese-explained `COLLECTION_ACCESS_MODE=rw` to the private deployment `.env`. Keeping a hardcoded`:ro` in the later machine overlay means setting the variable alone cannot change the effective final target mount. The alternative is an explicitly explained`:rw` for this authorized OCI deployment; the parameterized form is preferable for future operational control. Validate `docker compose config --format json` and then the actual container mounts. Normalize an omitted `read_only` field tofalse in rendered writable bind JSON.

Do not remove the machine override to “let the base variable work”: current `compose.collection.yaml:9` maps the entire named-volume root at `/collection/complete`, not its actual `complete` child. Historical OCI research already documented this and the generated host bind fixes it. Retain that correct physical source. Changing only its access mode preserves the source volume, item paths and same-volume rename behavior.

The only permitted effective configuration delta is NAS `/collection/complete` `read_only:true → false` plus the host-side parameter/comment. Keep NAS `/collection` state/staging/private-state, credentials, downloads, regular media, helper IPC and engine metadata at their original modes. Do not change the actual application environment, image, UID, security options, port publications, network membership or source-origin rules. Only recreate`nas` with`--no-deps --no-build --pull never`; the other13 container identities/images should remain unchanged. Exact-byte backups of `.env` and `deploy/compose.host.yaml` must stay server-private; rollback compares the current files to this task's candidate before restoring them.

### If RW still fails

RW mount mode and host DAC/ACL permission are independent checks. If a parent is not writable for the actual NAS UID/GID, inspect ownership, ACLs, traversal permissions, filesystem errors and actual errno. Do not run recursive chmod/chown or use0777. If correction is necessary, scope it to the diagnosed exact parent or use the appropriate narrow ACL and preserve original metadata for rollback. The current owner1000/mode0700 evidence makes broad permission changes unjustified.

### Safe permission-probe design

Run the probe inside the recreated real NAS container as the actual configured account1000:1000, not as root and not only in a different container. Probe representative comic and video source parents, or all diagnosed132 unique parents when practical and bounded. For each parent:

1. Resolve/validate the real parent below the expected physical complete subtree and bind it to the inspected root; reject links or changed identity. Do not print private media titles/filenames in public evidence; use a parent index/type.
2. Exclusively create a fresh random hidden task-owned directory in that actual parent with0700 (`mktemp -d` or equivalent). Creation proves this UID can add/remove entries in the affected parent. Never use or inspect the user's actual `.qiku-recycle-bin` as a writable test destination.
3. Inside the exclusive directory, create only a small known `.bin` payload and a flat child directory containing another `.bin` payload. Create a separate task-owned private bin under that same probe directory. Move each probe entity into the private probe bin and back, requiring no overwrite; compare device/inode and payload SHA before/after. This covers file/directory creation and same-volume rename/restore primitives without claiming a full application comic/video recycle transaction.
4. Unlink only the exact owned payload names and remove the resulting empty owned directories. No recursive deletion, wildcards, existing recycle-bin cleanup or unknown-file adoption. On unexpected children or identity change, preserve and report the probe rather than risk deleting anything else.
5. Assert no probe paths remain. Also verify `/collection` state-root writes fail and all unrelated mount modes are unchanged. A permission-denied result for the state root is sufficient when its exact mount isRO; do not weaken it to force a particular errno.

**Hidden-name caution:** `runScan` does not contain a general hidden-directory skip. It traverses paths through the publication gate; its comic detection counts supported image filename extensions without fully decoding the payload. Therefore a temporary `page.png` or `.mp4` can potentially be noticed by a concurrent scan despite a hidden ancestor. Use`.bin` payloads and avoid all media extensions. Such a directory has no supported image pages and does not form a comic; `.bin` does not match ordinary media types. Do not assert that a hidden prefix alone prevents indexing. This probe is intentionally OS permission evidence, while existing publication/recycle gates remain unchanged.

Compare relevant DB counts and immutable facts (including recycle entries) and the original media identities/membership before/after. Legitimate concurrent user/background work is not task damage, so preserve real timestamps and distinguish it if encountered. Do not create production fixture libraries/accounts or call DELETE on a real indexed item merely to prove permissions.

## Related Specs

- `.trellis/spec/backend/recycle-contract.md`: same-parent private bin, safe managed publication, no recursive purge, scoped collection mount permission, real-UID probe requirements.
- `.trellis/spec/backend/runtime-contract.md`: preserve live configuration/container identities and private rollback materials; owned-service-only recreation and real health evidence.
- `.trellis/spec/guides/private-connection-records-guide.md`: use`ssh instabox`, preserve private connection files and emit only redacted evidence.
- `.trellis/tasks/archive/2026-12/12-11-recycle-write-fix/summary.md`: older scoped-mount fix, while explicitly leaving real user-media operations untested.

## External References / Versions

No new external dependency or API behavior is proposed. This research is grounded in repository code/contracts and parent-collected current OCI evidence. Docker's rendered effective configuration and actual runtime mount modes remain the deployment authority; no internet source is needed to identify the local hardcoded read-only bind.

## Caveats / Not Found

- This researcher did not contact OCI, run a permission probe, modify configuration or execute media/DB operations. All current live facts above are attributed to the parent's`before.json`.
- The proposed probe does not prove real-user login, a full authorized API recycle/restore, a concurrent scan race, active-engine behavior or permanent cleanup. Preserve this limitation in the final summary instead of moving user media.
- The current task pointer was initially confirmed as this task, then another simultaneous session changed it to a comic-series task. Per parent instruction this researcher leaves it untouched and writes only the explicitly assigned research path.
- The base named-volume root/subtree issue is already documented historically. It should not expand this OCI mount repair into an unrelated base-template redesign.
