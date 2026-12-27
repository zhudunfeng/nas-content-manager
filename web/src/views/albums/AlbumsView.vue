<script setup lang="ts">
import type { ComponentPublicInstance } from 'vue'
import { albumTypes, validAlbumName } from '../../features/albums/albums'
import { useAlbums } from '../../features/albums/useAlbums'
import { formatDate, typeLabels } from '../../utils/format'
import type { Item } from '../../types/media'
import DialogShell from '../../components/shared/DialogShell.vue'
import Icon from '../../components/shared/Icon.vue'
import MediaCard from '../../components/catalog/MediaCard.vue'

const props = defineProps<{
  /** 当前账号内的内容刷新代次。 */
  refreshKey: number
}>()
const emit = defineEmits<{ openItem: [item: Item, context: Item[]] }>()
const {
  type, albums, activeAlbum, loading, listError, members, memberTotal, memberPage, memberLoading, memberError,
  dialog, target, name, dialogError, requiresRead, busy, feedback, candidates, candidateSearch, appliedSearch,
  candidatePage, candidateTotal, candidateLoading, candidateError, addedIDs, failedCovers, pageSize,
  candidateSize, dialogTitle, refresh, selectType, openAlbum, backToAlbums, changeMemberPage, showDialog,
  closeDialog, saveAlbum, deleteAlbum, reconcile, refreshCandidates, searchCandidates, changeCandidatePage,
  addItem, removeItem, favorite, openItem, coverFailed,
  safeCancel,
} = useAlbums((): number => props.refreshKey, (item: Item, context: Item[]): void => emit('openItem', item, context))

/** 将删除确认的安全按钮交给合集交互状态管理。 */
function bindSafeCancel(element: Element | ComponentPublicInstance | null): void {
  safeCancel.value = element instanceof HTMLButtonElement ? element : null
}
</script>

<template>
  <section class="media-albums" aria-label="我的合集">
    <div class="album-toolbar"><div class="album-types" role="group" aria-label="合集类型"><button v-for="kind in albumTypes" :key="kind" type="button" :class="{ active: type === kind }" :aria-pressed="type === kind" :disabled="busy" @click="selectType(kind)"><Icon :name="kind" :size="18" />{{ typeLabels[kind] }}合集</button></div><button type="button" class="primary-button" :disabled="busy || loading || !!listError" @click="showDialog('create')"><Icon name="plus" />新建合集</button></div>
    <p class="album-intro muted">把相关{{ typeLabels[type] }}整理到一起。合集仅自己可见，删除合集或移出内容都不会删除原文件。</p>
    <p v-if="listError" class="error-box" role="alert">{{ listError }}<button type="button" class="text-button" :disabled="loading || busy" @click="refresh">重新读取合集</button></p>
    <p v-if="feedback" class="album-feedback" role="status">{{ feedback }}</p>
    <template v-if="activeAlbum">
      <div class="album-detail-heading"><button type="button" class="text-button" :disabled="busy" @click="backToAlbums"><Icon name="back" :size="18" />全部合集</button><div class="album-heading-copy"><h2>{{ activeAlbum.name }}</h2><p class="muted">{{ typeLabels[activeAlbum.type] }}合集 · {{ memberTotal }} 个可见内容</p></div><div class="album-actions"><button type="button" class="secondary-button" :disabled="busy || loading || memberLoading" @click="showDialog('add', activeAlbum)"><Icon name="plus" :size="17" />添加内容</button><button type="button" class="secondary-button" :disabled="busy || loading" @click="refresh"><Icon name="refresh" :size="17" />刷新合集</button><button type="button" class="icon-button" :aria-label="`重命名合集：${activeAlbum.name}`" :disabled="busy || loading" @click="showDialog('rename', activeAlbum)"><Icon name="edit" :size="18" /></button><button type="button" class="icon-button danger-text" :aria-label="`删除合集：${activeAlbum.name}`" :disabled="busy || loading" @click="showDialog('delete', activeAlbum)"><Icon name="trash" :size="18" /></button></div></div>
      <p v-if="memberError" class="error-box" role="alert">{{ memberError }}<button type="button" class="text-button" :disabled="busy || memberLoading" @click="refresh">刷新成员</button></p>
      <p v-if="memberLoading && !members.length" class="album-loading" role="status"><span class="loader" />正在读取合集内容…</p>
      <div v-else-if="members.length" class="media-grid album-member-grid" :class="{ 'photo-grid': type === 'image', 'book-grid': type === 'comic' }" :aria-busy="memberLoading"><div v-for="item in members" :key="item.id" class="album-member"><MediaCard :item="item" @open="openItem" @favorite="favorite" /><button type="button" class="text-button album-remove" :aria-label="`从合集中移除：${item.title}`" :disabled="busy || memberLoading" @click="removeItem(item)"><Icon name="close" :size="15" />移出合集</button></div></div>
      <div v-else-if="!memberError" class="empty-state"><Icon name="albums" :size="48" /><h2>合集里还没有可见内容</h2><p>加入已有{{ typeLabels[type] }}，便于下次集中浏览。授权失效或进入回收站的内容会自动隐藏。</p><button type="button" class="primary-button" :disabled="busy || loading" @click="showDialog('add', activeAlbum)"><Icon name="plus" />添加内容</button></div>
      <div v-if="memberTotal > pageSize" class="pagination"><button type="button" class="secondary-button" :disabled="busy || memberLoading || memberPage <= 1" @click="changeMemberPage(-1)">上一页</button><span>第 {{ memberPage }} / {{ Math.ceil(memberTotal / pageSize) }} 页</span><button type="button" class="secondary-button" :disabled="busy || memberLoading || memberPage * pageSize >= memberTotal" @click="changeMemberPage(1)">下一页</button></div>
    </template>
    <template v-else>
      <p v-if="loading && !albums.length" class="album-loading" role="status"><span class="loader" />正在读取合集…</p>
      <div v-else-if="albums.length" class="album-grid" :aria-busy="loading"><article v-for="album in albums" :key="album.id" class="album-card"><button type="button" class="album-open" :aria-label="`打开合集：${album.name}`" :disabled="loading" @click="openAlbum(album)"><div class="album-art" :class="`shortcut-${album.type}`"><img v-if="album.coverUrl && !failedCovers.has(album.id)" :src="album.coverUrl" alt="" loading="lazy" decoding="async" @error="coverFailed(album.id)" /><Icon v-else :name="album.type" :size="42" /><span class="album-art-badge"><Icon name="albums" :size="15" />{{ typeLabels[album.type] }}合集</span></div><div class="album-card-copy"><h2>{{ album.name }}</h2><p>{{ album.itemCount }} 个可见内容 · {{ formatDate(album.updatedAt) }}</p></div></button><div class="album-card-actions"><button type="button" class="text-button" :aria-label="`重命名合集：${album.name}`" :disabled="busy || loading" @click="showDialog('rename', album)"><Icon name="edit" :size="16" />改名</button><button type="button" class="text-button danger-text" :aria-label="`删除合集：${album.name}`" :disabled="busy || loading" @click="showDialog('delete', album)"><Icon name="trash" :size="16" />删除合集</button></div></article></div>
      <div v-else-if="!listError" class="empty-state"><Icon name="albums" :size="50" /><h2>创建你的第一个{{ typeLabels[type] }}合集</h2><p>按系列、主题或自己的习惯，把相关内容放在一起。</p><button type="button" class="primary-button" @click="showDialog('create')"><Icon name="plus" />新建合集</button></div>
    </template>
  </section>

  <DialogShell v-if="dialog" :title="dialogTitle" @close="closeDialog">
    <div class="album-dialog" :aria-busy="busy">
      <template v-if="dialog === 'create' || dialog === 'rename'"><form class="album-name-form" @submit.prevent="saveAlbum"><p class="muted">{{ dialog === 'create' ? `创建仅自己可见的${typeLabels[type]}合集，之后可加入已有内容。` : '修改名称不会影响合集内的内容。' }}</p><label for="album-name">合集名称<input id="album-name" v-model="name" required maxlength="160" autofocus :disabled="busy || requiresRead" placeholder="例如：喜欢的系列" aria-describedby="album-name-hint" /></label><p id="album-name-hint" class="field-hint">1 至 80 个字符。每个账号最多创建 200 个合集。</p><p v-if="dialogError" class="error-box" role="alert">{{ dialogError }}</p><div class="dialog-actions"><button type="button" class="secondary-button" :disabled="busy" @click="closeDialog">取消</button><button v-if="requiresRead" type="button" class="primary-button" :disabled="busy || loading" @click="reconcile">读取最新合集</button><button v-else type="submit" class="primary-button" :disabled="busy || !validAlbumName(name)">{{ busy ? '保存中…' : dialog === 'create' ? '创建合集' : '保存名称' }}</button></div></form></template>
      <template v-else-if="dialog === 'delete'"><p>确定删除合集“{{ target?.name }}”？</p><p class="muted">合集中的{{ typeLabels[type] }}仍保留在媒体库，收藏、标签和阅读进度也会保留。</p><p v-if="dialogError" class="error-box" role="alert">{{ dialogError }}</p><div class="dialog-actions"><button :ref="bindSafeCancel" type="button" class="secondary-button" :disabled="busy" @click="closeDialog">保留合集</button><button v-if="requiresRead" type="button" class="primary-button" :disabled="loading || busy" @click="reconcile">读取最新合集</button><button v-else type="button" class="danger-button" :disabled="busy" @click="deleteAlbum">{{ busy ? '删除中…' : '确认删除合集' }}</button></div></template>
      <template v-else-if="dialog === 'add'"><p class="muted">加入“{{ target?.name }}”。只显示你有权访问的{{ typeLabels[type] }}，已加入的内容不会重复添加。</p><form class="album-search" @submit.prevent="searchCandidates"><label for="album-candidate-search">搜索可添加内容<input id="album-candidate-search" v-model="candidateSearch" maxlength="100" placeholder="按标题、文件名或标签查找" :disabled="busy" /></label><button type="submit" class="secondary-button" :disabled="busy || candidateLoading"><Icon name="search" :size="17" />搜索</button></form><p v-if="dialogError" class="error-box" role="alert">{{ dialogError }}<button v-if="requiresRead" type="button" class="text-button" :disabled="busy || loading" @click="reconcile">读取最新合集</button></p><p v-if="candidateError" class="error-box" role="alert">{{ candidateError }}<button type="button" class="text-button" :disabled="busy || candidateLoading" @click="refreshCandidates">重新读取内容</button></p><p v-if="candidateLoading" class="album-loading" role="status"><span class="loader" />正在读取可添加内容…</p><div v-else-if="candidates.length" class="album-candidates"><article v-for="item in candidates" :key="item.id" class="album-candidate"><span class="candidate-icon"><Icon :name="item.type" :size="23" /></span><div><h3>{{ item.title }}</h3><p>{{ item.relativePath }}</p></div><button type="button" class="secondary-button" :aria-label="`${addedIDs.has(item.id) ? '已加入合集' : '加入合集'}：${item.title}`" :disabled="busy || requiresRead || addedIDs.has(item.id)" @click="addItem(item)"><Icon :name="addedIDs.has(item.id) ? 'check' : 'plus'" :size="16" />{{ addedIDs.has(item.id) ? '已加入' : '加入' }}</button></article></div><p v-else-if="!candidateError" class="album-candidate-empty muted">{{ appliedSearch ? '没有匹配的内容，请调整搜索。' : `暂无可添加的${typeLabels[type]}，请先将内容加入媒体库。` }}</p><div v-if="candidateTotal > candidateSize" class="pagination album-candidate-pages"><button type="button" class="secondary-button" :disabled="busy || candidateLoading || candidatePage <= 1" @click="changeCandidatePage(-1)">上一页</button><span>第 {{ candidatePage }} / {{ Math.ceil(candidateTotal / candidateSize) }} 页</span><button type="button" class="secondary-button" :disabled="busy || candidateLoading || candidatePage * candidateSize >= candidateTotal" @click="changeCandidatePage(1)">下一页</button></div><p v-if="feedback" class="album-feedback" role="status">{{ feedback }}</p><div class="dialog-actions"><button type="button" class="primary-button" :disabled="busy" @click="closeDialog">完成</button></div></template>
    </div>
  </DialogShell>
</template>

<style scoped>
.media-albums { min-width: 0; }
.media-albums .text-button, .album-dialog .text-button { min-height: 44px; }
.album-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }
.album-types { display: flex; gap: 6px; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 4px; max-width: 100%; }
.album-types > button { display: flex; align-items: center; justify-content: center; gap: 8px; border: 0; border-radius: 7px; background: transparent; min-height: 44px; padding: 10px 14px; font-weight: 600; color: var(--muted); }
.album-types > button.active { background: var(--accent-soft); color: var(--accent); }
.album-intro { font-size: 12px; line-height: 1.9; margin: 20px 0 24px; }
.album-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 22px; }
.album-card { border: 1px solid var(--line); background: var(--surface); border-radius: 12px; min-width: 0; overflow: hidden; }
.album-open { display: block; background: transparent; border: 0; padding: 0; width: 100%; text-align: left; }
.album-art { display: flex; align-items: center; justify-content: center; position: relative; aspect-ratio: 16 / 10; overflow: hidden; }
.album-art.shortcut-video { background: var(--video-tint); color: var(--video-ink); }
.album-art.shortcut-comic { background: var(--comic-tint); color: var(--comic-ink); }
.album-art.shortcut-image { background: var(--image-tint); color: var(--image-ink); }
.album-art img { width: 100%; height: 100%; object-fit: cover; }
.album-art-badge { display: inline-flex; align-items: center; gap: 6px; position: absolute; left: 12px; bottom: 12px; border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 5px; padding: 6px 8px; font-size: 11px; }
.album-card-copy { padding: 18px 18px 10px; }
.album-card-copy h2 { font-size: 16px; line-height: 1.6; margin: 0; overflow-wrap: anywhere; }
.album-card-copy p { color: var(--muted); font-size: 12px; line-height: 1.8; margin: 7px 0 0; }
.album-card-actions { display: flex; justify-content: space-between; gap: 12px; padding: 0 14px 10px; }
.album-card-actions .text-button { min-height: 44px; padding: 8px 4px; font-size: 12px; }
.album-detail-heading { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 20px; margin: 8px 0 28px; }
.album-detail-heading > .text-button { min-height: 44px; }
.album-heading-copy { flex: 1; min-width: 0; }
.album-heading-copy h2 { margin: 0; font-size: 20px; line-height: 1.6; overflow-wrap: anywhere; }
.album-heading-copy p { font-size: 12px; margin: 5px 0 0; }
.album-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.album-actions .secondary-button { font-size: 12px; }
.album-member { min-width: 0; }
.album-remove { font-size: 12px; min-height: 44px; margin-top: 5px; }
.album-feedback { color: var(--accent); font-size: 12px; line-height: 1.9; overflow-wrap: anywhere; margin-block: 16px; }
.album-loading { display: flex; align-items: center; justify-content: center; gap: 12px; color: var(--muted); min-height: 140px; font-size: 13px; }
.media-albums .error-box { margin-bottom: 22px; }
.album-dialog { padding: 26px; min-width: 0; }
.album-dialog > p, .album-name-form > .muted { line-height: 1.9; font-size: 13px; overflow-wrap: anywhere; }
.album-name-form, .album-search label { display: flex; flex-direction: column; gap: 12px; }
.album-name-form > label { display: flex; flex-direction: column; gap: 9px; margin-top: 7px; font-size: 12px; }
.album-name-form input, .album-search input { width: 100%; min-width: 0; min-height: 44px; }
.album-name-form .field-hint { margin: 0; }
.album-dialog .dialog-actions { margin-top: 22px; flex-wrap: wrap; }
.album-search { display: flex; align-items: end; gap: 12px; margin-block: 20px; }
.album-search label { flex: 1; min-width: 0; font-size: 12px; }
.album-candidates { display: flex; flex-direction: column; gap: 10px; }
.album-candidate { display: flex; align-items: center; gap: 12px; border: 1px solid var(--line); border-radius: 9px; padding: 12px; min-width: 0; }
.candidate-icon { display: grid; place-items: center; background: var(--surface-subtle); border-radius: 8px; width: 44px; height: 48px; flex-shrink: 0; color: var(--muted); }
.album-candidate > div { flex: 1; min-width: 0; }
.album-candidate h3 { margin: 0; font-size: 13px; line-height: 1.7; overflow-wrap: anywhere; }
.album-candidate p { margin: 5px 0 0; color: var(--muted); font-size: 11px; line-height: 1.7; overflow-wrap: anywhere; }
.album-candidate .secondary-button { flex-shrink: 0; font-size: 12px; padding-inline: 12px; }
.album-candidate-empty { padding-block: 35px; text-align: center; line-height: 1.9; font-size: 13px; }
.album-candidate-pages { padding-block: 22px 0; }
@media (max-width: 767px) {
  .album-toolbar { align-items: stretch; gap: 12px; }
  .album-types { width: 100%; }
  .album-types > button { flex: 1; padding: 10px 6px; font-size: 12px; gap: 5px; }
  .album-toolbar > .primary-button { width: 100%; }
  .album-grid { grid-template-columns: minmax(0, 1fr); gap: 18px; }
  .album-detail-heading { align-items: start; }
  .album-detail-heading > .text-button { flex-basis: 100%; justify-content: start; }
  .album-actions { width: 100%; }
  .album-actions > .secondary-button { flex: 1; padding-inline: 10px; }
  .album-heading-copy h2 { font-size: 18px; }
  .album-dialog { padding: 21px 18px; }
  .album-search { flex-direction: column; align-items: stretch; }
  .album-search input, .album-name-form input { font-size: 16px; }
  .album-candidate { gap: 9px; padding: 11px; flex-wrap: wrap; }
  .album-candidate > div { min-width: calc(100% - 55px); }
  .album-candidate > button { width: 100%; }
}
</style>
