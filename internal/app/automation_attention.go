package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"strconv"
	"strings"
)

// automationFact 生成稳定异常身份，事实消息由现有服务脱敏后提供。
func automationFact(kind string, id string, cause string, message string, revision int64, actionKind string) AttentionItem {
	return AttentionItem{ID: collectionDigest(kind + "\x00" + id + "\x00" + cause), EntityKind: kind, EntityID: id, CauseCode: cause, State: "open", Message: message, Actions: []AttentionAction{{Kind: actionKind, Label: "查看并处理", EntityID: id, Revision: revision}}}
}

// collectAutomationFacts 完整读取每个权威域，任何读取错误都不允许批量解除告警。
func (a *App) collectAutomationFacts(ctx context.Context) ([]AttentionItem, error) {
	facts := []AttentionItem{}
	rows, err := a.db.QueryContext(ctx, downloadSelect+" WHERE archived=0")
	if err != nil {
		return nil, err
	}
	jobIDs := map[int64]bool{}
	for rows.Next() {
		d, e := scanDownload(rows)
		if e != nil {
			_ = rows.Close()
			return nil, e
		}
		jobIDs[d.ScanJobID] = true
		cause := ""
		message := d.LastError
		if d.State == "awaiting_selection" {
			cause = "selection"
			message = "下载文件清单已就绪，请确认需要获取的文件"
		} else if d.ImportState == "failed" || d.ImportState == "target_missing" {
			cause = "import"
		} else if d.State == "error" || d.State == "missing" {
			cause = "transfer"
		}
		if cause != "" {
			if message == "" {
				message = "下载任务需要检查，请查看当前任务事实"
			}
			facts = append(facts, automationFact("download", d.ID, cause, message, d.Revision, "download"))
		}
	}
	err = rows.Err()
	_ = rows.Close()
	if err != nil {
		return nil, err
	}
	rows, err = a.db.QueryContext(ctx, collectionSelect)
	if err != nil {
		return nil, err
	}
	for rows.Next() {
		t, e := scanCollectionTask(rows)
		if e != nil {
			_ = rows.Close()
			return nil, e
		}
		jobIDs[t.JobID] = true
		// BT派生任务与其下载共用一个入口，避免同一故障重复三次。
		if t.DownloadID != "" {
			continue
		}
		cause := ""
		if t.ImportState == "failed" {
			cause = "import"
		} else if t.State == "failed" || t.State == "reconciliation_required" {
			cause = "acquire"
		}
		if cause != "" {
			facts = append(facts, automationFact("collection", t.ID, cause, t.Message, t.Revision, "collection"))
		}
	}
	err = rows.Err()
	_ = rows.Close()
	if err != nil {
		return nil, err
	}
	sources, err := a.collectionSources(ctx)
	if err != nil {
		return nil, err
	}
	for _, s := range sources {
		if s.Enabled && s.LastError != "" {
			facts = append(facts, automationFact("source", s.ID, "connection", s.LastError, s.Revision, "source"))
		}
	}
	rows, err = a.db.QueryContext(ctx, "SELECT id,source_id,state,message FROM collection_external_actions WHERE state IN('uncertain','unconfirmed')")
	if err != nil {
		return nil, err
	}
	for rows.Next() {
		var id, source, state, message string
		if err = rows.Scan(&id, &source, &state, &message); err != nil {
			break
		}
		f := automationFact("external-action", id, "uncertain", message, 0, "source")
		f.Actions[0].EntityID = source
		f.Actions[0].Label = "核对外部操作结果"
		facts = append(facts, f)
	}
	if err == nil {
		err = rows.Err()
	}
	_ = rows.Close()
	if err != nil {
		return nil, err
	}
	rows, err = a.db.QueryContext(ctx, "SELECT id,message FROM jobs WHERE status='failed'")
	if err != nil {
		return nil, err
	}
	for rows.Next() {
		var id int64
		var message string
		if err = rows.Scan(&id, &message); err != nil {
			break
		}
		if !jobIDs[id] {
			facts = append(facts, automationFact("job", strconv.FormatInt(id, 10), "failed", message, 0, "job"))
		}
	}
	if err == nil {
		err = rows.Err()
	}
	_ = rows.Close()
	if err != nil {
		return nil, err
	}
	mappings, err := a.importMappingRecords(ctx)
	if err != nil {
		return nil, err
	}
	for _, m := range mappings {
		if m.Enabled && m.LastError != "" {
			facts = append(facts, automationFact("mapping", m.ID, "blocked", m.LastError, m.Revision, "mapping"))
		}
	}
	return facts, nil
}

// refreshAutomationAttention 在一个短事务内合并事实，同一事实不会刷修订或重置知悉。
func (a *App) refreshAutomationAttention(ctx context.Context) error {
	facts, err := a.collectAutomationFacts(ctx)
	if err != nil {
		return err
	}
	rows, err := a.db.QueryContext(ctx, "SELECT id,fact_hash,body FROM attention_items")
	if err != nil {
		return err
	}
	type existing struct {
		hash string
		item AttentionItem
	} // 已保存的安全投影快照。
	old := map[string]existing{}
	for rows.Next() {
		var id, hash, body string
		if err = rows.Scan(&id, &hash, &body); err != nil {
			break
		}
		var item AttentionItem
		if json.Unmarshal([]byte(body), &item) != nil {
			err = fmt.Errorf("异常记录不可读取")
			break
		}
		old[id] = existing{hash, item}
	}
	if err == nil {
		err = rows.Err()
	}
	_ = rows.Close()
	if err != nil {
		return err
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	stamp := now()
	seen := map[string]bool{}
	for _, f := range facts {
		seen[f.ID] = true
		hash := collectionDigest(f.Message + "\x00" + collectionJSON(f.Actions))
		previous, ok := old[f.ID]
		if ok && previous.item.State == "open" && previous.hash == hash {
			continue
		}
		f.Revision = 1
		f.FirstSeenAt = stamp
		f.LastSeenAt = stamp
		if ok {
			f.Revision = previous.item.Revision + 1
			f.FirstSeenAt = previous.item.FirstSeenAt
		}
		_, err = tx.ExecContext(ctx, "INSERT INTO attention_items(id,entity_kind,entity_id,cause_code,fact_hash,state,body) VALUES(?,?,?,?,?,'open',?) ON CONFLICT(id) DO UPDATE SET fact_hash=excluded.fact_hash,state='open',body=excluded.body", f.ID, f.EntityKind, f.EntityID, f.CauseCode, hash, collectionJSON(f))
		if err != nil {
			return err
		}
	}
	for id, previous := range old {
		if seen[id] || previous.item.State == "resolved" {
			continue
		}
		f := previous.item
		f.State = "resolved"
		f.ResolvedAt = stamp
		f.LastSeenAt = stamp
		f.Revision++
		if _, err = tx.ExecContext(ctx, "UPDATE attention_items SET state='resolved',body=? WHERE id=?", collectionJSON(f), id); err != nil {
			return err
		}
	}
	if err = tx.Commit(); err == nil {
		a.automation.lastRefreshedAt = stamp
		a.automation.stale = false
	}
	return err
}

// attentionByID 读取已持久化的异常快照。
func (a *App) attentionByID(ctx context.Context, id string) (AttentionItem, error) {
	var body string
	var item AttentionItem
	err := a.db.QueryRowContext(ctx, "SELECT body FROM attention_items WHERE id=?", id).Scan(&body)
	if err == nil {
		err = json.Unmarshal([]byte(body), &item)
	}
	return item, err
}

// acknowledgeAttention 仅在当前修订上记录知悉，保留未解决事实及原流程入口。
func (a *App) acknowledgeAttention(ctx context.Context, id string, revision int64) (AttentionItem, error) {
	item, err := a.attentionByID(ctx, id)
	if err != nil {
		return item, collectionProblem(404, "待处理事项不存在")
	}
	if item.Revision != revision {
		return item, collectionProblem(409, "事项已变化，请刷新后处理")
	}
	if item.Acknowledged {
		return item, nil
	}
	item.Acknowledged = true
	item.Revision++
	_, err = a.db.ExecContext(ctx, "UPDATE attention_items SET body=? WHERE id=?", collectionJSON(item), id)
	return item, err
}

// checkSnapshotAutomationStructure 要求四张真实STRICT表和精确可见字段，拒绝损坏的当前头快照。
func checkSnapshotAutomationStructure(ctx context.Context, conn *sql.Conn) error {
	columns := map[string]string{
		"acquisition_target_preferences": "user_id:INTEGER source_key:TEXT mode:TEXT content_type:TEXT body:TEXT root_signature:TEXT last_request_id:TEXT",
		"attention_items":                "id:TEXT entity_kind:TEXT entity_id:TEXT cause_code:TEXT fact_hash:TEXT state:TEXT body:TEXT",
		"collection_import_mappings":     "id:TEXT source_id:TEXT revision:INTEGER body:TEXT root_signature:TEXT directory:TEXT baseline_complete:INTEGER",
		"collection_import_observations": "mapping_id:TEXT unit_path:TEXT manifest_digest:TEXT files:TEXT first_seen_at:TEXT last_seen_at:TEXT stable_since:TEXT request_id:TEXT task_id:TEXT state:TEXT last_error:TEXT",
	}
	for table, declaration := range columns {
		var strict int
		if conn.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND name=? AND type='table'", table).Scan(&strict) != nil || strict != 1 {
			return fmt.Errorf("自动化备份表结构不受支持")
		}
		expected := map[string]string{}
		for _, field := range strings.Fields(declaration) {
			f := strings.SplitN(field, ":", 2)
			expected[f[0]] = f[1]
		}
		rows, err := conn.QueryContext(ctx, "SELECT name,type,hidden FROM pragma_table_xinfo(?)", table)
		if err != nil {
			return fmt.Errorf("自动化备份字段不可读取")
		}
		count := 0
		valid := true
		for rows.Next() {
			var name, kind string
			var hidden int
			if rows.Scan(&name, &kind, &hidden) != nil || hidden != 0 || expected[name] != kind {
				valid = false
			}
			count++
		}
		err = rows.Err()
		closeErr := rows.Close()
		if !valid || count != len(expected) || err != nil || closeErr != nil {
			return fmt.Errorf("自动化备份字段不受支持")
		}
	}
	return nil
}
