<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { uncertainAlbumWrite, validAlbumName } from '../../features/albums/albums'
import { typeLabels } from '../../utils/format'
import { sessionGeneration } from '../../stores/session'
import type { MediaAlbum } from '../../features/albums/types'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'

/** 当前内容及外层详情的写入状态。 */
interface Props {
  /** 仅用于同类型合集管理的授权内容。 */ item: Item
  /** 外层正在执行媒体操作时暂停合集变更。 */ disabled?: boolean
}
const props = defineProps<Props>()
const emit = defineEmits<{ changed: [] }>()
const albums = ref<MediaAlbum[]>([])
const selectedID = ref<string>('')
const name = ref<string>('')
const loading = ref<boolean>(false)
const busy = ref<boolean>(false)
const readError = ref<string>('')
const writeError = ref<string>('')
const feedback = ref<string>('')
const requiresRead = ref<boolean>(false)
const fieldID: string = `item-album-${useId()}`
const generation: number = sessionGeneration()
const selected = computed<MediaAlbum | undefined>((): MediaAlbum | undefined => albums.value.find((album: MediaAlbum): boolean => String(album.id) === selectedID.value))
const blocked = computed<boolean>((): boolean => !!props.disabled || busy.value || loading.value || requiresRead.value || !!readError.value)
let readRequest: AbortController | null = null
let writeRequest: AbortController | null = null
let disposed: boolean = false

/** 只应用仍属于当前账号和详情组件的结果。 */
function canApply(request: AbortController): boolean {
  return !disposed && !request.signal.aborted && generation === sessionGeneration()
}

/** 读取同类型合集及当前内容的真实成员状态，供未知写入结果核对。 */
async function refresh(): Promise<void> {
  if (disposed || generation !== sessionGeneration()) return
  readRequest?.abort()
  const request: AbortController = new AbortController()
  readRequest = request
  loading.value = true
  readError.value = ''
  try {
    const query: URLSearchParams = new URLSearchParams({ type: props.item.type, itemId: String(props.item.id) })
    const result = await api<{ albums: MediaAlbum[] }>(`/albums?${query}`, 'GET', undefined, request.signal)
    if (!canApply(request) || readRequest !== request) return
    albums.value = result.albums
    if (!albums.value.some((album: MediaAlbum): boolean => String(album.id) === selectedID.value)) selectedID.value = albums.value[0] ? String(albums.value[0].id) : ''
    requiresRead.value = false
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request) && readRequest === request) readError.value = errorMessage(error)
  } finally {
    if (canApply(request) && readRequest === request) { loading.value = false; readRequest = null }
  }
}

/** 幂等维护所选合集关系，成功后重新读取服务端状态。 */
async function changeMembership(): Promise<void> {
  if (blocked.value || !selected.value) return
  const album: MediaAlbum = selected.value
  const remove: boolean = album.containsItem
  const request: AbortController = new AbortController()
  writeRequest = request
  busy.value = true
  writeError.value = ''
  feedback.value = ''
  try {
    await api(`/albums/${album.id}/items/${props.item.id}`, remove ? 'DELETE' : 'PUT', undefined, request.signal)
    if (!canApply(request)) return
    feedback.value = remove ? `已从“${album.name}”移出，原内容仍保留。` : `已加入“${album.name}”。`
    console.info(remove ? '内容已移出合集' : '内容已加入合集')
    emit('changed')
    await refresh()
  } catch (error: unknown) {
    if (isAbort(error) || !canApply(request)) return
    requiresRead.value = true
    writeError.value = uncertainAlbumWrite(error) ? '操作结果尚未确认，请刷新合集后核对成员状态。' : errorMessage(error)
  } finally {
    if (canApply(request)) { busy.value = false; writeRequest = null }
  }
}

/** 在当前详情中创建同类型合集并加入内容，不弹出第二层对话框。 */
async function createAndAdd(): Promise<void> {
  if (blocked.value) return
  if (!validAlbumName(name.value)) { writeError.value = '合集名称需要 1 至 80 个字符。'; return }
  const request: AbortController = new AbortController()
  writeRequest = request
  busy.value = true
  writeError.value = ''
  feedback.value = ''
  let created: boolean = false
  try {
    const result = await api<{ album: MediaAlbum }>('/albums', 'POST', { name: name.value.trim(), type: props.item.type }, request.signal)
    if (!canApply(request)) return
    created = true
    selectedID.value = String(result.album.id)
    name.value = ''
    emit('changed')
    await api(`/albums/${result.album.id}/items/${props.item.id}`, 'PUT', undefined, request.signal)
    if (!canApply(request)) return
    feedback.value = `已创建“${result.album.name}”并加入当前内容。`
    console.info('合集已创建并加入内容')
    emit('changed')
    await refresh()
  } catch (error: unknown) {
    if (isAbort(error) || !canApply(request)) return
    requiresRead.value = true
    writeError.value = created ? '合集已创建，请刷新后核对内容是否加入，避免重复新建。' : uncertainAlbumWrite(error) ? '创建结果尚未确认，请刷新合集并核对后再操作。' : errorMessage(error)
  } finally {
    if (canApply(request)) { busy.value = false; writeRequest = null }
  }
}

/** 会话切换或详情卸载时取消请求并释放账号所属表单。 */
function clear(): void {
  readRequest?.abort()
  writeRequest?.abort()
  albums.value = []
  selectedID.value = ''
  name.value = ''
  readError.value = ''
  writeError.value = ''
  feedback.value = ''
}

onMounted((): void => { void refresh(); window.addEventListener('session-changing', clear) })
onBeforeUnmount((): void => { disposed = true; clear(); window.removeEventListener('session-changing', clear) })
</script>

<template>
  <section class="item-album-picker" aria-label="所属合集" :aria-busy="busy || loading">
    <div class="picker-heading"><h4><Icon name="albums" :size="17" />所属合集</h4><button type="button" class="text-button" :disabled="loading || busy || disabled" @click="refresh">{{ loading ? '读取中…' : '刷新合集' }}</button></div>
    <p class="field-hint">仅展示你的{{ typeLabels[item.type] }}合集，同一内容可加入多个合集。</p>
    <p v-if="readError" class="error-box" role="alert">{{ readError }}</p>
    <div v-if="albums.length" class="picker-controls">
      <label :for="fieldID">选择合集<select :id="fieldID" v-model="selectedID" :disabled="blocked"><option v-for="album in albums" :key="album.id" :value="String(album.id)">{{ album.name }}{{ album.containsItem ? ' · 已加入' : '' }}</option></select></label>
      <button type="button" class="secondary-button" :disabled="blocked || !selected" @click="changeMembership">{{ busy ? '处理中…' : selected?.containsItem ? '移出所选合集' : '加入所选合集' }}</button>
    </div>
    <p v-else-if="!loading && !readError" class="muted picker-empty">还没有{{ typeLabels[item.type] }}合集，可以在下方新建。</p>
    <form class="picker-create" @submit.prevent="createAndAdd"><label :for="`${fieldID}-new`">新合集名称<input :id="`${fieldID}-new`" v-model="name" maxlength="160" :disabled="blocked" placeholder="例如：想再看一次" /></label><button type="submit" class="secondary-button" :disabled="blocked || !validAlbumName(name)"><Icon name="plus" :size="16" />新建并加入</button></form>
    <p v-if="writeError" class="error-box" role="alert">{{ writeError }}</p>
    <p v-if="feedback" class="picker-feedback" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.item-album-picker { border-top: 1px solid var(--line); padding-top: 20px; margin-top: 24px; min-width: 0; }
.picker-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.picker-heading h4 { display: flex; gap: 8px; align-items: center; margin: 0; font-size: 14px; }
.picker-heading .text-button { min-height: 44px; flex-shrink: 0; }
.picker-controls, .picker-create { display: flex; align-items: end; gap: 10px; margin-top: 15px; min-width: 0; }
.picker-controls label, .picker-create label { display: flex; flex-direction: column; gap: 8px; font-size: 12px; flex: 1; min-width: 0; }
.picker-controls select, .picker-create input { min-height: 44px; width: 100%; min-width: 0; }
.picker-empty { font-size: 12px; margin-block: 14px; }
.picker-feedback { color: var(--accent); font-size: 12px; line-height: 1.8; }
.item-album-picker .error-box { margin-top: 14px; }
@media (max-width: 767px) { .picker-controls, .picker-create { flex-direction: column; align-items: stretch; } .picker-controls button, .picker-create button { width: 100%; } }
</style>
