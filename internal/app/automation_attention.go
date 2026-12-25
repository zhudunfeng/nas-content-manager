package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"strings"
)

// automationFact 生成稳定异常身份，事实消息由现有服务脱敏后提供。
func automationFact(kind string, id string, cause string, message string, revision int64, actionKind string) AttentionItem {
	return AttentionItem{ID: collectionDigest(kind + "\x00" + id + "\x00" + cause), EntityKind: kind, EntityID: id, CauseCode: cause, State: "open", Message: message, Actions: []AttentionAction{{Kind: actionKind, Label: "查看并处理", EntityID: id, Revision: revision}}}
}

// attentionFactsSQL 在单条语句内读取权威事实，正常任务只参与关联任务去重。
const attentionFactsSQL = `WITH linked_jobs AS MATERIALIZED (
 SELECT scan_job_id AS id FROM downloads WHERE archived=0
 UNION SELECT job_id FROM collection_tasks
), sources AS (SELECT body FROM collection_sources ORDER BY id LIMIT 64),
 mappings AS (SELECT body FROM collection_import_mappings ORDER BY id LIMIT 65)
SELECT 'download',id,
 CASE WHEN state='awaiting_selection' THEN 'selection' WHEN import_state IN('failed','target_missing') THEN 'import' ELSE 'transfer' END,
 CASE WHEN state='awaiting_selection' THEN '下载文件清单已就绪，请确认需要获取的文件'
      WHEN last_error<>'' THEN last_error ELSE '下载任务需要检查，请查看当前任务事实' END,
 revision,'',''
FROM downloads WHERE archived=0 AND (state IN('awaiting_selection','error','missing') OR import_state IN('failed','target_missing'))
UNION ALL
SELECT 'collection',id,CASE WHEN import_state='failed' THEN 'import' ELSE 'acquire' END,message,revision,'',''
FROM collection_tasks WHERE download_id='' AND (import_state='failed' OR state IN('failed','reconciliation_required'))
UNION ALL
SELECT 'job',CAST(j.id AS TEXT),'failed',j.message,0,'','' FROM jobs j
 LEFT JOIN linked_jobs l ON l.id=j.id WHERE j.status='failed' AND l.id IS NULL
UNION ALL
SELECT 'external-action',id,'uncertain',message,0,source_id,'' FROM collection_external_actions WHERE state IN('uncertain','unconfirmed')
UNION ALL
SELECT 'source','','','',0,'',body FROM sources
UNION ALL
SELECT 'mapping','','','',0,'',body FROM mappings`

// collectAutomationFacts 只组合告警所需字段，完整读取成功后才允许解除历史告警。
func (a *App) collectAutomationFacts(ctx context.Context) ([]AttentionItem, error) {
	rows, err := a.db.QueryContext(ctx, attentionFactsSQL)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	facts := []AttentionItem{}
	var mappingCount int
	for rows.Next() {
		var kind, id, cause, message, target, body string
		var revision int64
		if err = rows.Scan(&kind, &id, &cause, &message, &revision, &target, &body); err != nil {
			return nil, err
		}
		switch kind {
		case "source":
			var source CollectionSource
			if err = json.Unmarshal([]byte(body), &source); err != nil {
				return nil, err
			}
			if source.Enabled && source.LastError != "" {
				facts = append(facts, automationFact(kind, source.ID, "connection", source.LastError, source.Revision, kind))
			}
		case "mapping":
			mappingCount++
			if mappingCount > 64 {
				return nil, fmt.Errorf("自动入库映射超过64项上限")
			}
			var mapping importMappingRecord
			if err = json.Unmarshal([]byte(body), &mapping); err != nil {
				return nil, err
			}
			if mapping.Enabled && mapping.LastError != "" {
				facts = append(facts, automationFact(kind, mapping.ID, "blocked", mapping.LastError, mapping.Revision, kind))
			}
		case "external-action":
			fact := automationFact(kind, id, cause, message, revision, "source")
			fact.Actions[0].EntityID = target
			fact.Actions[0].Label = "核对外部操作结果"
			facts = append(facts, fact)
		default:
			facts = append(facts, automationFact(kind, id, cause, message, revision, kind))
		}
	}
	if err = rows.Err(); err != nil {
		return nil, err
	}
	return facts, nil
}

// refreshAutomationAttention 在一个短事务内合并事实，同一事实不会刷修订或重置知悉。
func (a *App) refreshAutomationAttention(ctx context.Context) error {
	facts, err := a.collectAutomationFacts(ctx)
	if err != nil {
		return err
	}
	// 已恢复的历史只在同一事实再次出现时读取，保留原首次时间和修订。
	ids := make([]string, 0, len(facts))
	for _, fact := range facts {
		ids = append(ids, fact.ID)
	}
	rows, err := a.db.QueryContext(ctx, `SELECT id,fact_hash,body FROM attention_items WHERE state='open'
 UNION ALL SELECT a.id,a.fact_hash,a.body FROM json_each(?) f
 JOIN attention_items a ON a.id=f.value WHERE a.state='resolved'`, collectionJSON(ids))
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
	var changed, resolved int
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
		changed++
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
		resolved++
	}
	if err = tx.Commit(); err == nil {
		a.automation.lastRefreshedAt = stamp
		a.automation.stale = false
		if changed != 0 || resolved != 0 {
			a.logger.DebugContext(ctx, "待处理事项已更新", "changed", changed, "resolved", resolved)
		}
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
