<script setup lang="ts">
import { computed, useId } from 'vue'
import { cleanupDateFormatter, cleanupPolicyLabels, cleanupRetentionMax, cleanupRetentionMin, cleanupWeekdays, formatCleanupTime } from '../../features/maintenance/cleanup'
import { useCleanupSettings } from '../../features/maintenance/useCleanupSettings'

const {
  settings, draft, working, locked, changed, valid, failure, feedback, refresh, save,
} = useCleanupSettings()
const titleID: string = `cleanup-settings-${useId()}`
const dateFormatter = computed<Intl.DateTimeFormat | null>((): Intl.DateTimeFormat | null => cleanupDateFormatter(settings.value?.timezone ?? 'UTC'))
</script>

<template>
  <section class="settings-panel cleanup-settings" :aria-labelledby="titleID">
    <div class="cleanup-header">
      <div>
        <h2 :id="titleID">历史记录定时清理</h2>
        <p v-if="settings" class="field-hint" :id="`${titleID}-timezone`">执行时间按 NAS 服务时区（{{ settings.timezone }}）设置。</p>
      </div>
      <button type="button" class="secondary-button" :disabled="working !== null" @click="refresh">读取已保存设置</button>
    </div>
    <p v-if="working === 'read' && !settings" class="muted cleanup-message" role="status">正在读取定时清理设置…</p>
    <form v-if="settings" :aria-busy="working !== null" class="cleanup-form" @submit.prevent="save">
      <div class="cleanup-policies">
        <fieldset v-for="(policy, index) in draft" :key="policy.id" :disabled="locked" class="cleanup-policy">
          <legend>{{ cleanupPolicyLabels[policy.id].title }}</legend>
          <p class="field-hint" :id="`${titleID}-${policy.id}-scope`">{{ cleanupPolicyLabels[policy.id].description }}</p>
          <label class="cleanup-enabled">
            <input v-model="policy.enabled" type="checkbox" :aria-describedby="`${titleID}-${policy.id}-scope`" />
            启用定时清理
          </label>
          <div class="cleanup-fields">
            <label>
              <span>执行频率</span>
              <select v-model="policy.weekday">
                <option v-for="(label, day) in cleanupWeekdays" :key="day" :value="day - 1">{{ label }}</option>
              </select>
            </label>
            <label>
              <span>执行时间</span>
              <input v-model="policy.time" type="time" step="60" required :aria-describedby="`${titleID}-timezone`" />
            </label>
            <label>
              <span>保留天数</span>
              <input
                v-model="policy.retentionDays"
                type="number"
                :min="cleanupRetentionMin"
                :max="cleanupRetentionMax"
                step="1"
                inputmode="numeric"
                required
                :aria-describedby="`${titleID}-retention`"
              />
            </label>
          </div>
          <dl v-if="settings.policies[index]" class="cleanup-status">
            <div>
              <dt>下次执行</dt>
              <dd>
                <time v-if="settings.policies[index].nextRun" :datetime="settings.policies[index].nextRun ?? undefined">
                  {{ formatCleanupTime(settings.policies[index].nextRun, dateFormatter) }}
                </time>
                <span v-else>{{ settings.policies[index].enabled ? '等待排程' : '未启用' }}</span>
              </dd>
            </div>
            <div>
              <dt>最近执行</dt>
              <dd v-if="settings.policies[index].lastRun" class="cleanup-run">
                <time :datetime="settings.policies[index].lastRun.finishedAt">{{ formatCleanupTime(settings.policies[index].lastRun.finishedAt, dateFormatter) }}</time>
                <span>已清理 {{ settings.policies[index].lastRun.removed }} 条<span v-if="settings.policies[index].lastRun.failed"> · 失败 {{ settings.policies[index].lastRun.failed }} 项</span></span>
                <span v-if="settings.policies[index].lastRun.error" class="cleanup-run-error">{{ settings.policies[index].lastRun.error }}</span>
              </dd>
              <dd v-else>尚未执行</dd>
            </div>
          </dl>
        </fieldset>
      </div>
      <p class="field-hint" :id="`${titleID}-retention`">保留天数可设为 {{ cleanupRetentionMin }} 至 {{ cleanupRetentionMax }}。到期后按各类规则清理。</p>
      <div class="cleanup-actions">
        <button type="submit" class="primary-button" :disabled="locked || !changed || !valid">
          {{ working === 'save' ? '正在保存…' : '保存清理设置' }}
        </button>
        <span v-if="changed && working !== 'save'" class="field-hint">有未保存的更改</span>
      </div>
    </form>
    <p v-if="failure" class="error-box cleanup-message" role="alert">{{ failure }}</p>
    <p v-if="feedback" class="cleanup-message cleanup-feedback" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.cleanup-settings { grid-column: 1 / -1; }
.cleanup-header, .cleanup-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.cleanup-header .field-hint { margin-top: 6px; overflow-wrap: anywhere; }
.cleanup-header button, .cleanup-actions button { min-height: 44px; }
.cleanup-form { display: grid; gap: 16px; margin-top: 22px; }
.cleanup-policies { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 18px; }
.cleanup-policy { border: 1px solid var(--line); padding: 12px 14px 14px; border-radius: 8px; }
.cleanup-policy legend { padding: 0 6px; margin: 0 0 0 -4px; color: var(--text); font-size: 13px; font-weight: 600; }
.cleanup-policy > .field-hint { min-height: 2lh; }
.cleanup-enabled { flex-direction: row; align-items: center; min-height: 44px; font-size: 12px; cursor: pointer; }
.cleanup-enabled > input { width: 18px; min-height: 18px; height: 18px; padding: 0; margin: 0; accent-color: var(--accent); }
.cleanup-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.cleanup-fields label { min-width: 0; font-size: 12px; }
.cleanup-fields input, .cleanup-fields select { width: 100%; }
.cleanup-fields label:last-child { grid-column: 1 / -1; }
.cleanup-actions { justify-content: flex-start; }
.cleanup-status { display: grid; gap: 8px; margin: 16px 0 0; padding-top: 12px; border-top: 1px solid var(--line); font-size: 12px; }
.cleanup-status > div { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 10px; align-items: baseline; }
.cleanup-status dt { color: var(--muted); }
.cleanup-status dd { margin: 0; overflow-wrap: anywhere; }
.cleanup-run { display: grid; gap: 3px; }
.cleanup-run-error { color: var(--danger); }
.cleanup-message { margin-top: 12px; font-size: 12px; }
.cleanup-feedback { color: var(--accent); }
</style>
