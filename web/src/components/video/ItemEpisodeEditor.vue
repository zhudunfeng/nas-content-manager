<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import { episodeLabel, uncertainSeriesWrite, validVideoTitle, videoCoordinate } from '../../features/video/video-series'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'

/** 原视频详情中的共享季集资料，不修改媒体文件和个人进度。 */
interface Props { /** 当前原视频内容。 */ item: Item; /** 管理员可以维护公共季集。 */ admin: boolean; /** 外部内容操作期间禁用写入。 */ disabled?: boolean }
const props = defineProps<Props>()
const emit = defineEmits<{ updated: [item: Item]; openSeries: [seriesId: number] }>()
const editing = ref<boolean>(false)
const title = ref<string>('')
const season = ref<string>('1')
const episode = ref<string>('1')
const episodeTitle = ref<string>('')
const busy = ref<boolean>(false)
const failure = ref<string>('')
const feedback = ref<string>('')
const requiresRead = ref<boolean>(false)
const titleInput = ref<HTMLInputElement | null>(null)
const generation: number = sessionGeneration()
let request: AbortController | null = null
let disposed: boolean = false

/** 从当前已确认归属初始化草稿，独立视频使用第一季第一集。 */
async function openEditor(): Promise<void> {
  if (busy.value || props.disabled) return
  title.value = props.item.episode?.seriesTitle || ''
  season.value = String(props.item.episode?.seasonNumber ?? 1)
  episode.value = String(props.item.episode?.episodeNumber ?? 1)
  episodeTitle.value = props.item.episode?.episodeTitle || ''
  editing.value = true
  failure.value = ''
  feedback.value = ''
  await nextTick()
  titleInput.value?.focus()
}

/** 只接受同一账号和组件仍在挂载时的响应。 */
function canApply(current: AbortController): boolean { return !disposed && !current.signal.aborted && request === current && generation === sessionGeneration() }

/** 不确定写入结果通过GET核对，不能直接自动再发一遍修改。 */
async function reconcile(): Promise<void> {
  if (busy.value) return
  const current: AbortController = new AbortController()
  request = current
  busy.value = true
  try {
    const result = await api<{ item: Item }>(`/items/${props.item.id}`, 'GET', undefined, current.signal)
    if (!canApply(current)) return
    emit('updated', result.item)
    editing.value = false
    requiresRead.value = false
    failure.value = ''
    feedback.value = '已核对当前季集资料。'
  } catch (error: unknown) { if (!isAbort(error) && canApply(current)) failure.value = errorMessage(error) }
  finally { if (canApply(current)) busy.value = false }
}

/** 验证并保存管理员修正，重扫会保留人工季集资料。 */
async function save(): Promise<void> {
  if (busy.value || requiresRead.value || !props.admin || props.disabled) return
  const seasonNumber: number | null = videoCoordinate(season.value, 0, 999)
  const episodeNumber: number | null = videoCoordinate(episode.value, 1, 9999)
  if (!validVideoTitle(title.value, 160) || !validVideoTitle(episodeTitle.value, 240, true) || seasonNumber === null || episodeNumber === null) { failure.value = '剧名为 1–160 字；季号为 0–999，集号为 1–9999；分集标题最多 240 字。'; return }
  await mutate('PUT', { seriesTitle: title.value.trim(), seasonNumber, episodeNumber, episodeTitle: episodeTitle.value.trim() })
}

/** 显式设为独立视频，后续重扫不自动恢复错误归属。 */
async function detach(): Promise<void> {
  if (busy.value || requiresRead.value || !props.admin || props.disabled) return
  await mutate('DELETE')
}

/** 共享季集写入统一处理结果与未知状态，原内容由服务器重新返回。 */
async function mutate(method: 'PUT' | 'DELETE', body?: { /** 修正剧名。 */ seriesTitle: string; /** 修正季号。 */ seasonNumber: number; /** 修正集号。 */ episodeNumber: number; /** 分集标题。 */ episodeTitle: string }): Promise<void> {
  const current: AbortController = new AbortController()
  request = current
  busy.value = true
  failure.value = ''
  feedback.value = ''
  try {
    const result = await api<{ item: Item }>(`/items/${props.item.id}/episode`, method, body, current.signal)
    if (!canApply(current)) return
    emit('updated', result.item)
    editing.value = false
    feedback.value = method === 'DELETE' ? '已设为独立视频，重扫会保留这个决定。' : '季集资料已保存，重扫会保留人工修正。'
    console.info(method === 'DELETE' ? '视频剧集归属已移除' : '视频季集资料已修正', { itemId: props.item.id })
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(current)) { requiresRead.value = uncertainSeriesWrite(error); failure.value = `${errorMessage(error)}${requiresRead.value ? '，请先核对当前资料。' : ''}` }
  } finally { if (canApply(current)) busy.value = false }
}

onBeforeUnmount((): void => { disposed = true; request?.abort() })
</script>

<template>
  <section class="item-episode-editor" aria-label="剧集归属" :aria-busy="busy">
    <div class="episode-editor-heading"><h3>剧集归属</h3><button v-if="admin && !editing" class="text-button" type="button" :disabled="busy || disabled || requiresRead" @click="openEditor">{{ item.episode ? '修改季集' : '设置季集' }}</button></div>
    <div v-if="item.episode" class="episode-membership"><button class="text-button episode-series-link" type="button" :disabled="busy" @click="emit('openSeries', item.episode.seriesId)">{{ item.episode.seriesTitle }}<Icon name="chevron" :size="15" /></button><p>{{ episodeLabel(item.episode) }}<span v-if="item.episode.episodeTitle"> · {{ item.episode.episodeTitle }}</span></p><small>{{ item.episode.metadataSource === 'manual' ? '人工维护' : '自动识别' }}</small></div>
    <p v-else class="field-hint">独立视频。{{ admin ? '可设置剧名与季集号，将它归入剧集。' : '' }}</p>
    <form v-if="editing" class="episode-editor-form" @submit.prevent="save"><label>剧集名称<input ref="titleInput" v-model="title" required maxlength="160" :disabled="busy || requiresRead || disabled" /></label><div class="episode-coordinate-fields"><label>季号<input v-model="season" type="text" inputmode="numeric" pattern="[0-9]{1,3}" maxlength="3" required :disabled="busy || requiresRead || disabled" /></label><label>集号<input v-model="episode" type="text" inputmode="numeric" pattern="[0-9]{1,4}" maxlength="4" required :disabled="busy || requiresRead || disabled" /></label></div><label>分集标题（可选）<input v-model="episodeTitle" maxlength="240" :disabled="busy || requiresRead || disabled" /></label><p class="field-hint">季号 0 表示特别篇。人工修正优先于自动识别，不改动原视频。</p><div class="episode-editor-actions"><button type="button" class="secondary-button" :disabled="busy" @click="editing = false">取消</button><button type="submit" class="primary-button" :disabled="busy || requiresRead || disabled">{{ busy ? '保存中…' : '保存季集' }}</button></div><button v-if="item.episode" type="button" class="text-button" :disabled="busy || requiresRead || disabled" @click="detach">设为独立视频</button></form>
    <p v-if="failure" class="error-box" role="alert">{{ failure }}</p><button v-if="requiresRead" class="secondary-button" type="button" :disabled="busy" @click="reconcile">核对当前资料</button><p v-if="feedback" class="field-hint" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.item-episode-editor { border-top: 1px solid var(--line); padding-top: 18px; margin-top: 20px; min-width: 0; }
.episode-editor-heading { display: flex; align-items: center; justify-content: space-between; gap: 14px; }
.episode-editor-heading h3 { margin: 0; font-size: 14px; }
.episode-editor-heading button, .episode-editor-form > .text-button { min-height: 44px; }
.episode-membership p { font-size: 13px; margin: 4px 0 8px; overflow-wrap: anywhere; }
.episode-membership small { color: var(--muted); font-size: 12px; }
.episode-series-link { min-height: 44px; text-align: left; overflow-wrap: anywhere; }
.episode-editor-form { margin-top: 12px; display: flex; flex-direction: column; gap: 14px; }
.episode-editor-form label { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.episode-coordinate-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.episode-coordinate-fields input { width: 100%; min-width: 0; }
.episode-editor-actions { display: flex; gap: 10px; flex-wrap: wrap; justify-content: end; }
</style>
