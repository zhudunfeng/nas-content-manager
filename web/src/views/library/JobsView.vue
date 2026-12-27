<script setup lang="ts">
import Icon from '../../components/shared/Icon.vue'
import { formatDate } from '../../utils/format'
import { jobLabel } from '../../features/library/job-label'
import type { Job, Library } from '../../features/library/types'

defineProps<{
  /** 扫描与衍生任务列表。 */
  jobs: Job[]
  /** 用于显示任务所属的媒体库名称。 */
  libraries: Library[]
  /** 媒体库元数据读取错误。 */
  metadataError: string
}>()
const emit = defineEmits<{ action: [job: Job, action: 'cancel' | 'retry'] }>()
</script>

<template>
  <div class="section-note">
    <Icon name="jobs" />
    <p>任务与进度保存在本地数据库，重启后会继续处理。失败任务可重试，取消不会删除已发现的内容。</p>
  </div>
  <div v-if="jobs.length" class="job-list">
    <article v-for="job in jobs" :key="job.id" class="job-row">
      <div class="job-status-icon" :class="`job-${job.status}`">
        <span v-if="job.status === 'running'" class="loader" /><Icon
          v-else
          :name="
            job.status === 'completed'
              ? 'check'
              : job.status === 'failed'
                ? 'warning'
                : job.status === 'cancelled'
                  ? 'close'
                  : 'clock'
          "
        />
      </div>
      <div class="job-copy">
        <h2>
          {{ libraries.find((library): boolean => library.id === job.libraryId)?.name || `媒体库 #${job.libraryId}`
          }}<span class="status-pill" :class="{ warning: job.status === 'failed' }">{{ jobLabel(job.status) }}</span>
        </h2>
        <p>{{ job.message || (job.kind === 'scan' ? '索引媒体目录' : '生成元数据和封面') }}</p>
        <small
          >{{ job.kind === 'scan' ? '目录扫描' : '衍生处理' }} · 已处理 {{ job.processed }} 项 ·
          {{ formatDate(job.updatedAt) }}</small
        >
      </div>
      <button
        v-if="job.status === 'running' || job.status === 'queued'"
        class="secondary-button"
        @click="emit('action', job, 'cancel')"
      >
        取消</button
      ><button
        v-else-if="job.status === 'failed' || job.status === 'cancelled'"
        class="secondary-button"
        @click="emit('action', job, 'retry')"
      >
        <Icon name="refresh" :size="16" />重试
      </button>
    </article>
  </div>
  <div v-else-if="!metadataError" class="empty-state">
    <Icon name="check" :size="48" />
    <h2>一切就绪</h2>
    <p>添加媒体库后，扫描和封面任务会显示在这里。</p>
  </div>
</template>
