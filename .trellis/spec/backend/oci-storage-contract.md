# OCI data-volume operations contract

## 1. Scope / Trigger

Applies when connecting or mounting an existing OCI iSCSI block volume on the production host. OCI `ATTACHED` proves the cloud-side attachment only; guest device recognition, filesystem preparation and mounting are separate states. Use `ssh instabox` and the ignored private connection record for transport. Do not migrate application paths as an implicit part of mounting a disk.

## 2. Signatures

The reviewed per-operation runner accepts `connect`, `prepare`, `mount`, then `verify`. Each stage receives a fixed target object and checks IMDS v2 before any storage operation:

| Field | Type | 中文配置说明 |
|---|---|---|
| `phase` | string enum | 本次唯一执行阶段；上一阶段证据核对后才继续 |
| `instanceId` | string | 必须与远端实例元数据一致的实例标识 |
| `volumeId` | string | 必须与 OCI 附加信息一致的数据卷标识 |
| `iqn` | string | 精确的目标 iSCSI 标识，只登录该目标 |
| `portal` | string | OCI 提供的数据端点，禁止猜测或全目标登录 |
| `sizeBytes` | integer | 按 OCI 容量计算的精确设备字节数 |
| `mountpoint` | absolute path | 数据挂载目录，必须为空目录或已挂载同一文件系统 |

Use `iscsiadm -m node -T <iqn> -p <portal>` for scoped node operations, UUID for persistent filesystem identity, and `systemctl start` rather than restarting existing iSCSI services.

## 3. Contracts

- Resolve the exact target through `/dev/disk/by-path`, require one whole device with the expected size, and exclude the root device, mounted descendants and holders. Device names such as `/dev/sdb` alone are not identity.
- Preserve existing recognized filesystems. A fresh disk may be initialized only after recording no partitions, no recognized signatures, no consumers, and zero-filled sampled beginning/end regions. Samples do not prove that every byte on the volume is zero or that historical content never existed.
- Back up `/etc/fstab` and relevant node settings before changing them. A phase marker binds all reentry to the same instance, volume, target and device; an interrupted new GPT is not authorization to initialize an unrelated partition.
- Configure `node.startup=automatic` and verify enabled/active `open-iscsi.service` and `iscsid.service` against the actual installed units. Stopping `open-iscsi.service` can unmount and log out targets.
- The UUID fstab entry uses `defaults,_netdev,nofail,x-systemd.requires=open-iscsi.service,x-systemd.device-timeout=30s`. Add Chinese explanations for every option in the managed configuration block. `_netdev` selects network-mount dependencies; `requires` adds service requirement and ordering; `nofail` allows boot to proceed without this mount; device timeout limits only device waiting, not total boot duration.
- Ownership adjustment is limited to the top level of a filesystem newly created in this operation. Preserve ownership on existing filesystems; never recursively change permissions.

## 4. Validation & Error Matrix

| Observation | Required behavior |
|---|---|
| Metadata, volume target, size or root exclusion fails | Stop before disk writes |
| Existing unknown signature, multiple filesystems or occupied device | Preserve data and stop for analysis |
| Existing recognized filesystem | Mount without formatting or changing existing ownership |
| New blank disk, all guards satisfied | Create one GPT Linux partition and ext4 without force flags |
| Nonempty mount directory or conflicting fstab entry | Stop without hiding existing files |
| UUID ambiguity or mount source mismatch | Fail acceptance; never use a guessed device |
| Mount failure | Retain backup and diagnostic evidence; never automatically reformat |

## 5. Good / Base / Bad Cases

Good: exact target, staged inspection, UUID mount, automatic node login and verified network dependencies. Base: inspect both cloud attachment and guest state before diagnosing capacity. Bad: equate OCI attachment with a mounted filesystem, use device ordering as identity, force mkfs, restart iSCSI for a boot test, or silently relocate production data.

## 6. Tests Required

Capture pre-initialization signatures and device ancestry, actual mounted UUID/type/capacity, a uniquely named create/read/remove probe under the operator UID, persisted node startup and enabled services, generated systemd mount dependencies, unchanged root identity and unchanged production container IDs/StartedAt. Use bounded commands and retain failed evidence. Do not claim reboot acceptance from enabled flags or unit syntax checks; a reboot is a separate operational action.

Operation-specific evidence and actual acceptance live in `.trellis/tasks/archive/2026-12/12-19-adun003-data-volume/`; the temporary operation scripts are ignored under `.runtime/ops/`.

## 7. Wrong vs Correct

Wrong: initialize `/dev/sdb` because it is absent from `df`, then append a device path to fstab. Correct: bind the OCI target to its by-path device, inspect partitions/signatures/consumers, preserve existing data, and persist only a verified unique filesystem UUID with network startup dependencies.


## Scenario: NAS directories migrated to a data volume

### 1. Scope / Trigger

For the explicitly authorized relocation of collection, data and uploads. A physical copy changes Dev/Ino even when bytes, permissions and timestamps match. Existing upload and recycle identities must not be treated as portable values.

### 2. Signatures

The maintained overlay is deploy/compose.oci-storage.yaml; python3 -B scripts/deploy_oci.py checks only, --apply updates NAS, and --include-worker also updates the collection worker. Build intended images separately. scripts/verify_oci_storage.py --boot performs storage checks without a Docker dependency.

### 3. Contracts

- Containers bind the real /mnt/data/nas_data/{data,uploads,collection} sources directly. Original paths are compatibility links. Container /data, /uploads, /collection, /collection/complete and /run/nas-collection paths remain stable. The collection state root stays read-only to NAS, with only the authorized complete subtree writable.
- Put the overlay last in `COMPOSE_FILE`. Each bind uses `create_host_path: false`. Compose 2.35 JSON omits false values, so a typed `bind: {}` is the same false semantic; explicit true or missing/wrong bind objects must fail.
- NAS_STORAGE_ROOT names the true host root. OCI_COLLECTION_COMPLETE_READ_ONLY is a boolean matching existing COLLECTION_ACCESS_MODE; true is the default. Expected UUID comes from the checker parameter or its documented instance default, never from an unconsumed environment label.
- Stop all identified writers before final checksum synchronization and SQLite validation. Preserve numeric owners, ACL/xattrs, modes, mtimes and in-scope hardlink relationships. Keep original stopped data privately until acceptance and a separate cleanup decision.
- An offline one-time rebind may change only verified physical identity fields in upload/recycle records and markers after old stored identities match old objects and full new copies match. Bind apply to the reviewed dry-run plan before any writes; normal product identity checks remain unchanged.
- Docker unless-stopped recovery bypasses a manual Compose wrapper. The installed global Docker drop-in requires the mounted storage and runs the UUID/path guard before daemon startup. This gates other containers on the next daemon start too; do not claim current daemon or instance reboot validation from daemon-reload.
- Old tar code that adds a compatibility symlink may archive only the link. For a consistent database-directory backup, stop writers, validate the mounted UUID and resolve only the expected data root, then archive that real root including required sidecars. Never follow arbitrary embedded symlinks globally.
- Build contexts and source bundles exclude collection, uploads, data, engines, run, migration backups and runtime records. Updating source must not replace compatibility links or their targets.

### 4. Validation & Error Matrix

Wrong UUID, absent mount, extra writers, unexpected nested mount, conflicting destination, copy difference, unknown stored identity, changed reviewed plan, extra Compose changes or mismatched runtime inode means stop and preserve evidence. Unknown states are not permission to clear markers or rewrite entire identity tables.

### 5. Good / Base / Bad Cases

Good: explicit new binds, legacy compatibility links, exact identity conversion and unchanged container paths. Base: an online pre-copy reduces downtime but is not an SQLite backup. Bad: copy only a live library.db, retain old Dev/Ino values after cross-volume copy, or launch containers on root-disk fallback directories when the data volume is absent.

### 6. Tests Required

Check the full stopped copy, exact database/marker plan, existing ready recycle content without moving it, current upload runtime identities and startup logs, actual container bind source inode/device and permissions, stable business tables, unchanged non-target container IDs/start times, public health/assets and the installed Docker dependency graph. Use isolated wrong-UUID/missing-mount fixtures, not a production disk disconnect. Preserve failed reports and the distinction between pre-copy, stopped copy, identity conversion and post-start facts.

An explicitly authorized later instance reboot is a separate acceptance stage: record a private before baseline and a changed boot ID, confirm the intended iSCSI session and filesystem UUID automatically recover, verify the mount becomes active before Docker and the actual boot-time ExecStartPre exits zero, and compare all original container IDs/images/settings. Allow bounded health-check warmup before judging recovery. Do not replace an unsuccessful automatic-start result with a manual repair and call it automatic. Keep historical no-reboot reports unchanged and link the later reboot evidence separately; a reused read-only acceptance script does not itself prove it performed a reboot. Actual example: the task's reboot-verify-attempt3.json and reboot-acceptance.json.

### Production SQLite migration during image rollout

- Verify `Connection.backup` while the original app is still running. After the last connection closes, WAL and SHM sidecar files may disappear; a read-only bind can then prevent even a read-only SQLite connection from reopening the WAL database. For the offline check, use the app UID and a writable bind to the verified data directory while keeping the SQLite connection itself read-only. If a failure occurs before migration or configuration writes, restore the previous service directly before further diagnosis.
- Rehearse the exact migration against a recent production snapshot before stopping service. If known pre-existing orphans block a table copy, never delete them as an incidental part of deployment. Any compatibility migration must use the frozen release DDL in one transaction, verify integrity, protected row digests, and the exact existing foreign-key violations before committing, and limit the relaxation to that migration connection. Rehearse rollback with the previous binary; never restore a historical backup over later writes, and refuse a down migration if new rows use features the older schema cannot represent. Evidence: `.trellis/tasks/12-24-nas-auto-204261f-release/`.

### 7. Wrong vs Correct

Wrong: depend on links as deployment configuration and assume matching file hashes preserve physical ownership markers. Correct: use the explicit host overlay, retain links only for compatibility, and rebind only the exact identity fields justified by a stopped-copy plan. Source: .trellis/tasks/archive/2026-12/12-19-adun003-nas-data-migration/.

## Scenario: ADUN003 NAS download storage

### 1. Scope / Trigger

Relocate the NAS BT/managed download root only. Plugin downloads continue under `/collection`.

### 2. Signatures

- `NAS_STORAGE_ROOT/downloads`: the real source of NAS `/downloads`; `OCI_DOWNLOAD_READ_ONLY` is a boolean matching `DOWNLOAD_ACCESS_MODE` (`ro` by default).
- `deploy/systemd/nas-downloads.mount`: install under the escaped name of its `Where` path. Docker pulls it in through its existing `RequiresMountsFor` drop-in.
- `scripts/verify_oci_storage.py --boot`: verify both mounts before daemon restart. `--compose` also checks all OCI Compose binds and the helper's fixed engine root.

### 3. Contracts

- NAS binds the real target directly with `create_host_path: false`. The fixed `/opt/nas-content-manager/engines/downloads` host location remains a real bind mount of the same device and inode; do not change `ENGINE_HOST_ROOT` or the existing dynamic container templates. The helper sees the mount at `/managed/downloads` and the five engine consumers see it at `/downloads`.
- Existing engine config, connection manifests, helper state, images and internal save paths stay in place. Stop the affected containers before copying and reopen all mounts afterward; a host-side bind does not update already opened container mounts. Preserve old content underneath the host bind for rollback.

### 4. Validation & Error Matrix

Missing or incorrect volume/mount, conflicting destination contents, active downloads, unknown persistent identities, new writes or incompatible effective Compose configuration require stopping before a destructive switch. Confirm unchanged volume/engine paths and resume the same managed containers; never initialize replacement engines to fix a mount problem.

### 5. Good / Base / Bad Cases

Good: a direct read-only NAS mount and five writable consumers on the same data disk. Base: an empty download volume still needs the original `staging` and `complete` directories and their numeric permissions. Bad: update NAS alone and leave qBittorrent writing to the old filesystem.

### 6. Tests Required

Compare effective Compose before and after, verify the boot guard and systemd dependency without rebooting, check write access as UID/GID 1000, compare device/inode in all seven consumer namespaces, and verify existing images, untouched containers and the production HTTPS routes.

### 7. Wrong vs Correct

Wrong: substitute a symlink into the helper's fixed bind template or attach only the NAS to the new disk. Correct: use a verified persistent host bind alongside NAS's direct binding. See `docs/oci-storage-deployment.md`.

## Scenario: ADUN003 ordinary media storage

### 1. Scope / Trigger

Move only the NAS `/media` root. Existing library paths remain at `/media` and its children; downloads, collections and uploads use their own roots.

### 2. Signatures

`NAS_STORAGE_ROOT/media` is the actual host source; `OCI_MEDIA_READ_ONLY` matches `MEDIA_ACCESS_MODE` (`ro`/`true` by default). On OCI the final override supersedes `MEDIA_PATH` from the base Compose file.

### 3. Contracts

The OCI overlay directly binds the pre-existing media directory with `create_host_path: false`. The boot guard requires it to be a real directory on the verified volume. The deployment guard checks read and traversal access as the app user, and also write access for an explicit writable mount. Keep the same container path and preserve the old host directory for rollback.

### 4. Validation & Error Matrix

A missing root, incorrect volume, source linked elsewhere, permissions mismatch or unexpected consumer stops the change. If payloads or physical recycle identities exist, verify their migration before switching. Do not rewrite library paths or clear recycle records as a shortcut.

### 5. Good / Base / Bad Cases

Good: an empty, operator-managed host directory becomes the new read-only `/media` source. Base: existing media must be copied and verified before switch. Bad: create an empty system-disk directory automatically when the data volume is lost.

### 6. Tests Required

Compare effective Compose with only `/media` allowed to change, verify the source device/inode inside NAS, exercise a mismatched access flag, check public health, and verify other container IDs and start times are unchanged.

### 7. Wrong vs Correct

Wrong: change `MEDIA_PATH` alone and allow a fallback mount. Correct: keep the final OCI overlay and enforce the intended real source in the deployment guard.

## Scenario: ADUN003 managed collection media storage

### 1. Scope / Trigger

Relocate the shared finished-media root for MoviePilot, AutoBangumi, Sonarr and Radarr. Worker `/collection`, BT `/downloads`, ordinary `/media` and private component volumes are independent.

### 2. Signatures

`NAS_STORAGE_ROOT/collection-media` is the read-only direct source of NAS `/collection-media`. `deploy/systemd/nas-collection-media.mount` installs under the escaped name of `ENGINES_ROOT/collection-media`, where `ENGINES_ROOT` is the existing `ENGINE_HOST_ROOT`.

### 3. Contracts

Keep the fixed engine bind source, component `/data` and helper `/managed/collection-media` on one physical root. Preserve existing marker contents, modes and ownership by a stopped copy; do not generate a new marker or take over a new root. NAS continues to authorize only `library`. The boot and deployment checks require both managed host aliases to reference their matching real storage roots.

### 4. Validation & Error Matrix

An unexpected mount/consumer, live deployment task, conflicting target, copy or marker mismatch, or unresolved media identity prevents the switch. Retain the old directory below the bind; do not automatically revert to stale data after new writes.

### 5. Good / Base / Bad Cases

Good: reconnect the same four components and helper to the verified bind. Base: the role may contain only its ownership marker and empty library structure; both are required migration data. Bad: recreate the role as a new empty directory or use a symlink to evade fixed Docker source checks.

### 6. Tests Required

Compare the stopped tree and marker; verify Docker's mount dependency and both actual selected source paths. Compare device/inode for NAS, helper and all four components; inspect helper ownership status and keep all unaffected containers unchanged.

### 7. Wrong vs Correct

Wrong: point NAS at a different copy of organized media. Correct: maintain a direct NAS mount plus a durable component alias of the exact same directory.

## Scenario: ADUN003 host runtime storage

1. Scope: relocate host build caches, temporary files and operational evidence only. No service container binds that directory.
2. Paths: exact `/opt/nas-content-manager/.runtime` symlink to `/mnt/data/nas_data/.runtime`; callers keep using `scripts/project_env.py` and the project-facing path.
3. Preserve numeric owners, modes, hardlinks and extended attributes. Keep private evidence outside release bundles; do not dereference the alias in source publishing.
4. Stop if the target is occupied, the mount is incorrect, or a writer, live socket, lock or container uses the directory. An idle terminal in the old directory must reopen the path; retain its old copy while it is in use.
5. A stale socket file may be preserved as inert metadata only after confirming no process listens on it. Do not infer a socket file implies a running service.
6. Verify full copy checksums and metadata before switching, exercise the project entry as the directory owner, and compare existing container IDs and start times. Do not unmount a production disk to test rejection.
7. Wrong: broadly enable symlink traversal or copy a live writer. Correct: validate the expected volume and exact root, use a reversible namespace switch, and verify the active path before cleanup.
