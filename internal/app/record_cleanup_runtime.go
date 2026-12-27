package app

import (
	"context"
	"errors"
	"time"
)

const (
	recordCleanupClockCheck = time.Minute     // 定期重新核对墙上时钟，处理服务时钟变化。
	recordCleanupTimeout    = 2 * time.Minute // 单次清理的数据库和执行端核对预算。
)

// nextRecordCleanup 在服务时区查找严格晚于当前时刻的下一次本地排程。
func nextRecordCleanup(policy recordCleanupPolicy, after time.Time) time.Time {
	clock, _ := time.Parse("15:04", policy.Time) // 规则发布前已校验时间格式。
	year, month, day := after.Date()
	// 用无时区跳变的日期游标枚举本地日历日，避免 AddDate 遇到跳时或跳日时偏移到错误日期。
	calendar := time.Date(year, month, day, 0, 0, 0, 0, time.UTC)
	for days := 0; days < 15; days++ {
		date := calendar.AddDate(0, 0, days)
		if policy.Weekday != recordCleanupDaily && int(date.Weekday()) != policy.Weekday {
			continue
		}
		year, month, day := date.Date()
		due := time.Date(year, month, day, clock.Hour(), clock.Minute(), 0, 0, after.Location())
		if due.Year() != year || due.Month() != month || due.Day() != day || due.Hour() != clock.Hour() || due.Minute() != clock.Minute() {
			continue // 夏令时跳过的本地时刻没有对应排程。
		}
		// 冬令时回拨出现同一个时刻两次时，只采用较早的一次。
		start, _ := due.ZoneBounds()
		if !start.IsZero() {
			_, currentOffset := due.Zone()
			_, previousOffset := start.Add(-time.Second).Zone()
			if delta := previousOffset - currentOffset; delta > 0 {
				earlier := due.Add(-time.Duration(delta) * time.Second)
				if earlier.Year() == year && earlier.Month() == month && earlier.Day() == day && earlier.Hour() == due.Hour() && earlier.Minute() == due.Minute() {
					due = earlier
				}
			}
		}
		if due.After(after) {
			return due
		}
	}
	return time.Time{}
}

// startRecordCleanup 恢复设置并由唯一调度器领取排程，应用退出时等待实际清理完成。
func (a *App) startRecordCleanup() {
	a.loadRecordCleanup()
	a.recordCleanup.running = make(map[string]bool, len(recordCleanupIDs))
	a.wg.Add(1)
	go func() {
		defer a.wg.Done()
		timer := time.NewTimer(recordCleanupClockCheck)
		defer timer.Stop()
		for a.ctx.Err() == nil {
			pending, wait := a.recordCleanup.takeDue(time.Now())
			for _, policy := range pending {
				a.wg.Add(1)
				go func(policy recordCleanupPolicy) {
					defer a.wg.Done()
					a.runRecordCleanup(policy)
				}(policy)
			}
			timer.Reset(wait)
			select {
			case <-a.ctx.Done():
				return
			case <-a.recordCleanup.wake:
				timer.Stop()
			case <-timer.C:
			}
		}
	}()
}

// takeDue 在配置锁下领取到期规则，同一种清理未完成时不会启动第二次。
func (state *recordCleanupState) takeDue(now time.Time) ([]recordCleanupPolicy, time.Duration) {
	state.mu.Lock()
	defer state.mu.Unlock()
	var pending []recordCleanupPolicy
	wait := recordCleanupClockCheck
	for _, policy := range state.settings.Policies {
		due, enabled := state.next[policy.ID]
		if !enabled || due.IsZero() || state.running[policy.ID] {
			continue
		}
		if due.After(now) {
			wait = min(wait, due.Sub(now))
			continue
		}
		state.next[policy.ID] = nextRecordCleanup(policy, now)
		state.running[policy.ID] = true
		pending = append(pending, policy)
	}
	return pending, wait
}

// runRecordCleanup 按开始时间计算截止点，记录每种清理实际完成的结果。
func (a *App) runRecordCleanup(policy recordCleanupPolicy) {
	started := time.Now()
	cutoff := started.UTC().Add(-time.Duration(policy.RetentionDays) * 24 * time.Hour)
	ctx, cancel := context.WithTimeout(a.ctx, recordCleanupTimeout)
	defer cancel()
	a.logger.InfoContext(ctx, "开始定时清理历史记录", "kind", policy.ID, "count", policy.RetentionDays)
	var removed, failed int64
	var err error
	switch policy.ID {
	case "jobs":
		removed, err = a.pruneJobRecords(ctx, cutoff)
	case "nas-logs":
		if a.serviceLogs == nil {
			err = errors.New("主服务安全日志不可用")
		} else {
			removed, err = a.serviceLogs.PruneBefore(cutoff)
		}
	case "collection":
		removed, failed, err = a.pruneCollectionRecords(ctx, cutoff)
	}
	result := recordCleanupResult{StartedAt: started.UTC(), FinishedAt: time.Now().UTC(), Removed: removed, Failed: failed}
	if err != nil {
		result.Failed++
		result.Error = "部分清理步骤未完成，请查看 NAS 服务日志"
	} else if failed > 0 {
		result.Error = "部分收集任务无法安全清理，已保留原记录"
	}
	if result.Failed != 0 {
		a.logger.WarnContext(ctx, "历史记录定时清理未全部完成", "kind", policy.ID, "count", removed, "reason", err)
	} else {
		a.logger.InfoContext(ctx, "历史记录定时清理已完成", "kind", policy.ID, "count", removed)
	}
	a.finishRecordCleanup(policy.ID, result)
}

// finishRecordCleanup 保存最近结果并释放执行占位，失败时继续在当前进程展示真实结果。
func (a *App) finishRecordCleanup(id string, result recordCleanupResult) {
	state := &a.recordCleanup
	state.mu.Lock()
	defer state.mu.Unlock()
	state.last[id] = result
	if _, err := a.publishRecordCleanup(recordCleanupResultsFile, state.last); err != nil {
		a.logger.Warn("最近一次定时清理结果的持久化未确认", "kind", id)
	}
	delete(state.running, id)
	state.notify()
}

// notify 合并调度器唤醒请求，配置保存与清理收尾均不等待接收方。
func (state *recordCleanupState) notify() {
	select {
	case state.wake <- struct{}{}:
	default:
	}
}
