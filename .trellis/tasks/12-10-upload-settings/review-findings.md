# Upload settings backend review

Reviewed on 2026-12-10 against `prd.md`, `check.jsonl`, the local upload contract and the capability settings contract.

## Findings fixed

- `internal/app/upload_process.go`: recovered publication could hold a session lock while hashing a large final file. A control request could then hold the settings commit gate while waiting for that lock, indirectly delaying disabling. Publication now releases the session lock during bounded streaming verification, registers its cancellable context, and reacquires the commit gate followed by the session lock for final state, ownership and target checks plus publication.
- `internal/app/upload_process.go`: a cancelled worker could observe an error before disabling and write a failure after a rapid disable/enable sequence. `updateWorkError` synchronizes the context check with the settings commit gate; process, initial publication and reconciliation error updates reuse it. Disabled sentinel errors pause work. Final publication already holds the gate and uses the direct error writer without recursively acquiring a read lock.
- `internal/app/upload_process.go`: revoking an invalid acknowledged chunk could mutate its receipt after disabling. `unconfirmPart` now acquires the commit gate and exits on disabled or cancelled work before touching the root or ledger.

## Verification

All commands ran through `python -B scripts/project_env.py --` with controlled cache and temporary paths under `.runtime/`.

- `go test ./internal/app -run TestUploadReview -count=20`: passed. Two temporary regression tests executed 20 times: a cancelled worker waiting on the commit gate during off/on preserves processing state, error and revision; a disabled chunk revocation returns before accessing absent root/database handles. The temporary source `internal/app/upload_settings_review_test.go` was removed after verification per `AGENTS.md`.
- `go vet ./...`: passed after the final source edit.
- `go test ./...`: passed after removing the temporary source; the project currently has no permanent Go unit test files.
- `go build -o .runtime/verify/upload-review/nas.exe ./cmd/nas`: passed after the final source edit.
- The race build was not run: the controlled Go environment has CGO disabled and `-race` reports that it requires CGO. The deterministic locking checks are supporting evidence, not a substitute claim for a race-detector run.
- Actual HTTP/frontend and unified-artifact regression evidence is maintained by the parent task and the reusable integration verifiers; this review does not replace it.

## Limits and reusable decisions

- Long publication hashing must hold neither the settings commit gate nor a session lock that a gate holder might wait for. Before committing a failure from cancellable work, check its original context while holding the same gate as the settings write.
- Settings persistence syncs the temporary file, replaces it via root-relative `os.Root.Rename`, then attempts directory synchronization. This review does not establish Windows or other filesystem power-loss/crash atomicity. No stronger durability statement should be inferred from successful local restart tests.
- No task archive, deployment, commit or persistent unit-test source was created by this review. Final unified binary/frontend verification remains owned by the parent task.

Sources: `internal/app/upload_process.go`, `internal/app/upload_settings.go`, `internal/app/upload_runtime.go`, `internal/app/upload_store.go`, `.trellis/spec/backend/upload-contract.md`, `.trellis/spec/backend/capability-settings-contract.md`.
