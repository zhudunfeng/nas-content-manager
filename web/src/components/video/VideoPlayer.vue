<script setup lang="ts">
import { formatSize } from '../../utils/format'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'
import OriginalDownloadButton from '../original-download/OriginalDownloadButton.vue'
import { useVideoPlayback } from '../../features/video/useVideoPlayback'
import type { VideoPlayerEvents } from '../../features/video/useVideoPlayback'

/** 原有阅读器提供的已鉴权视频条目，不接收任意外部地址。 */
interface Props {
  /** 当前视频及其探测到的格式、封面和时长。 */ item: Item
}
const props = defineProps<Props>()
const emit = defineEmits<VideoPlayerEvents>()

const {
  nodeKey, status, failure, notice, waiting, restorable, adapted, showMetrics, playbackRate, pictureInPictureAvailable,
  fullscreenAvailable, mediaReady, paused, muted, metrics, playbackRates, format, sequential, unindexedFlv, canSeek,
  modeLabel, updateMetrics, clock, mediaError, metadataLoaded, canPlay, mediaEvent, togglePlayback, toggleMuted,
  seekBy, changeRate, togglePictureInPicture, toggleFullscreen, getMedia, release, retry,
} = useVideoPlayback(props, emit)
defineExpose({ getMedia, release, retry })
</script>

<template>
  <section ref="root" class="video-player" aria-label="视频播放器">
    <div class="video-screen" :aria-busy="waiting">
      <video :key="nodeKey" ref="video" :controls="restorable || !adapted" playsinline preload="metadata" :poster="item.coverUrl" :aria-label="`播放视频：${item.title}`" @loadedmetadata="metadataLoaded" @durationchange="mediaEvent" @timeupdate="mediaEvent" @play="mediaEvent" @pause="mediaEvent" @playing="mediaEvent" @waiting="mediaEvent" @seeking="mediaEvent" @seeked="mediaEvent" @ended="mediaEvent" @progress="updateMetrics" @canplay="canPlay" @ratechange="mediaEvent" @volumechange="mediaEvent" @error="mediaError" />
      <span v-if="waiting && !failure" class="video-waiting" aria-hidden="true"><span class="video-spinner"></span>{{ status }}</span>
    </div>
    <div class="video-player-toolbar">
      <div class="video-player-shortcuts">
        <button v-if="adapted && !restorable" type="button" class="secondary-button" :aria-label="paused ? '开始播放视频' : '暂停视频'" :disabled="!!failure" @click="togglePlayback"><Icon :name="paused ? 'play' : 'pause'" :size="16" />{{ paused ? '播放' : '暂停' }}</button>
        <button v-if="adapted && !restorable" type="button" class="secondary-button" :aria-label="muted ? '取消视频静音' : '视频静音'" :aria-pressed="muted" @click="toggleMuted">{{ muted ? '取消静音' : '静音' }}</button>
        <button type="button" class="secondary-button" aria-label="后退10秒" :disabled="!canSeek" @click="seekBy(-10)">−10 秒</button>
        <button type="button" class="secondary-button" aria-label="前进10秒" :disabled="!canSeek" @click="seekBy(10)">+10 秒</button>
        <label class="video-rate">倍速<select :value="playbackRate" aria-label="播放速度" @change="changeRate"><option v-for="rate in playbackRates" :key="rate" :value="rate">{{ rate }}×</option></select></label>
      </div>
      <div class="video-player-shortcuts">
        <button v-if="pictureInPictureAvailable" type="button" class="secondary-button" aria-label="画中画" :disabled="!mediaReady || !!failure" @click="togglePictureInPicture">画中画</button>
        <button v-if="fullscreenAvailable" type="button" class="secondary-button" aria-label="播放器全屏" @click="toggleFullscreen">全屏</button>
        <button type="button" class="secondary-button" aria-label="播放信息" :aria-expanded="showMetrics" @click="showMetrics = !showMetrics"><Icon name="info" :size="16" />播放信息</button>
        <button type="button" class="secondary-button" @click="retry">重新连接视频</button>
      </div>
    </div>
    <p class="video-player-status" role="status"><span :class="{ 'video-status-busy': waiting }"></span>{{ status }}<span class="video-mode-label">{{ modeLabel }}</span></p>
    <p v-if="sequential || unindexedFlv" class="video-player-hint">{{ sequential ? '此 TS 视频支持从头顺播，暂不支持跨区间跳转或断点续播；原有保存位置会保留。' : '此 FLV 暂无可用关键帧索引，支持顺播，暂不保存或恢复位置。' }}</p>
    <div v-if="failure" class="video-player-error" role="alert"><Icon name="warning" :size="20" /><span>{{ failure }}</span><OriginalDownloadButton :item="item" /></div>
    <div v-else-if="notice" class="video-player-notice" role="status"><span>{{ notice }}</span></div>
    <dl v-if="showMetrics" class="video-player-metrics" aria-label="播放信息详情">
      <div><dt>格式</dt><dd>{{ format }} · {{ adapted ? '流式解封装' : '浏览器直放' }}</dd></div>
      <div><dt>播放位置</dt><dd>{{ clock(metrics.current) }} / {{ metrics.duration > 0 ? clock(metrics.duration) : '时长待探测' }}</dd></div>
      <div><dt>前向缓冲</dt><dd>{{ metrics.ahead.toFixed(1) }} 秒</dd></div>
      <div><dt>已缓冲比例</dt><dd>{{ metrics.duration > 0 ? `${metrics.percent.toFixed(1)}%` : '总时长未知' }}</dd></div>
      <div><dt>元数据等待</dt><dd>{{ metrics.metadataMs === null ? '等待中' : `${metrics.metadataMs} 毫秒` }}</dd></div>
      <div><dt>文件大小</dt><dd>{{ formatSize(item.size) }}</dd></div>
    </dl>
  </section>
</template>

<style scoped>
.video-player { flex: 1; min-height: 0; min-width: 0; width: 100%; display: flex; flex-direction: column; gap: 12px; padding: 24px; overflow: auto; color: var(--text); }
.video-screen { position: relative; display: flex; flex: 1; min-height: 120px; background: #080b0e; border-radius: 10px; overflow: hidden; }
.video-screen video { width: 100%; height: 100%; max-height: none; min-height: 120px; object-fit: contain; }
.video-waiting { position: absolute; top: 12px; left: 12px; display: inline-flex; align-items: center; gap: 8px; padding: 8px 12px; max-width: calc(100% - 24px); border-radius: 8px; font-size: 12px; background: #101820e6; color: #f3f4f6; pointer-events: none; }
.video-spinner { width: 14px; height: 14px; border: 2px solid #a4aebc66; border-top-color: #5eead4; border-radius: 50%; animation: video-spin 1s linear infinite; }
.video-player-toolbar, .video-player-shortcuts { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.video-player-toolbar { justify-content: space-between; }
.video-player-shortcuts > button { min-height: 44px; padding: 8px 12px; font-size: 12px; }
.video-rate { display: inline-flex; flex-direction: row; align-items: center; gap: 8px; font-size: 12px; }
.video-rate select { min-height: 44px; padding: 8px 10px; }
.video-player-status { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 0; font-size: 12px; color: var(--text); }
.video-player-status > span:first-child { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); }
.video-player-status > .video-status-busy:first-child { background: var(--warning); }
.video-mode-label { margin-left: auto; color: var(--muted); }
.video-player-hint { margin: 0; font-size: 12px; color: var(--warning); line-height: 1.7; }
.video-player-error, .video-player-notice { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; padding: 12px; border: 1px solid var(--border); border-radius: 9px; background: var(--surface); font-size: 12px; line-height: 1.7; }
.video-player-error { color: var(--danger); border-color: var(--danger); }
.video-player-error > span, .video-player-notice > span { flex: 1 1 220px; overflow-wrap: anywhere; }
.video-player-error > button, .video-player-notice > button { min-height: 44px; }
.video-player-error > a { min-height: 44px; display: inline-flex; align-items: center; }
.video-player-metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin: 0; padding: 14px; border: 1px solid var(--border); border-radius: 9px; background: var(--surface-subtle); font-size: 12px; }
.video-player-metrics > div { min-width: 0; }
.video-player-metrics dt { color: var(--muted); margin-bottom: 5px; }
.video-player-metrics dd { margin: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.video-player:fullscreen { background: var(--bg); padding: 20px; }
@keyframes video-spin { to { transform: rotate(360deg); } }
@media (max-width: 600px) {
  .video-player { gap: 10px; padding: 12px; }
  .video-player-shortcuts { gap: 6px; }
  .video-player-shortcuts > button { padding: 8px 10px; }
  .video-player-toolbar { gap: 10px; }
  .video-player-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 8px; }
  .video-mode-label { margin-left: 0; }
}
@media (max-height: 500px) {
  .video-player { overflow: auto; padding: 10px 12px; }
  .video-screen, .video-screen video { min-height: 110px; }
  .video-player-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (prefers-reduced-motion: reduce) { .video-spinner { animation: none; } }
</style>
