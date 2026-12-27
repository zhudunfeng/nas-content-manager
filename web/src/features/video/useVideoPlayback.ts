import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from 'vue'
import type Mpegts from 'mpegts.js'
import { extension } from '../../utils/format'
import { sessionGeneration, sessionUserID } from '../../stores/session'
import type { Item } from '../../types/media'
import { connectMpegts } from './mpegts-playback'

/** 浏览器真实媒体事件统一交由父阅读器保存播放进度。 */
export interface VideoPlayerEvents {
  ready: [media: HTMLVideoElement]
  loadedmetadata: []
  durationchange: []
  timeupdate: []
  pause: []
  seeked: []
  ended: []
  status: [message: string]
  error: [message: string]
  resetting: [position: number | null]
  restorable: [enabled: boolean, confirmed: boolean]
}

type EmitPlayback = <Event extends keyof VideoPlayerEvents>(event: Event, ...args: VideoPlayerEvents[Event]) => void

/** 播放信息只保留数值，不包含源地址和浏览器原始错误。 */
interface PlaybackMetrics {
  /** 当前播放位置，单位秒。 */ current: number
  /** 实际有限时长，未知时为零。 */ duration: number
  /** 当前播放位置所在缓冲区的剩余秒数。 */ ahead: number
  /** 全部已缓冲区间占有限时长的比例。 */ percent: number
  /** 本次连接至元数据可用的毫秒数。 */ metadataMs: number | null
}

/** 每个播放器实例维护独立的连接代次、控制与浏览器媒体事件。 */
export function useVideoPlayback(props: Readonly<{ item: Item }>, emit: EmitPlayback) {
  /** 当前播放器根节点，全屏时包含画面及所有辅助控制。 */
  const root = useTemplateRef<HTMLElement>('root')
  /** 本次连接实际使用的视频节点，重试时替换以隔离旧媒体事件。 */
  const video = useTemplateRef<HTMLVideoElement>('video')
  /** 连接代次对应的节点键。 */
  const nodeKey = ref<number>(0)
  /** 显示给用户的中文播放状态。 */
  const status = ref<string>('正在准备视频…')
  /** 可操作的错误信息，不显示第三方异常正文。 */
  const failure = ref<string>('')
  /** 长时间加载或控制操作的就近提示。 */
  const notice = ref<string>('')
  /** 正在读取元数据、等待分片或跳转。 */
  const waiting = ref<boolean>(true)
  /** 当前连接可否恢复及保存随机播放位置。 */
  const restorable = ref<boolean>(true)
  /** 当前连接是否使用浏览器 MSE 解封装。 */
  const adapted = ref<boolean>(false)
  /** 可折叠信息面板开关，仅在本次播放器内生效。 */
  const showMetrics = ref<boolean>(false)
  /** 当前播放速度，保持与浏览器实际速率一致。 */
  const playbackRate = ref<number>(1)
  /** 当前浏览器支持画中画操作。 */
  const pictureInPictureAvailable = ref<boolean>(false)
  /** 当前浏览器支持包含播放器控制区的全屏。 */
  const fullscreenAvailable = ref<boolean>(false)
  /** 元数据实际就绪状态，未知总时长的顺播也可使用画中画。 */
  const mediaReady = ref<boolean>(false)
  /** 顺播控制区的实际暂停状态。 */
  const paused = ref<boolean>(true)
  /** 顺播控制区的实际静音状态。 */
  const muted = ref<boolean>(false)
  /** 播放信息从媒体事件更新，不启动轮询计时器。 */
  const metrics = ref<PlaybackMetrics>({ current: 0, duration: 0, ahead: 0, percent: 0, metadataMs: null })
  /** 可选倍速以本次设备实际 video.playbackRate 为准。 */
  const playbackRates: readonly number[] = [0.5, 0.75, 1, 1.25, 1.5, 2]
  /** 未收到可用元数据或持续缓冲时，三十秒后提供手动重连入口。 */
  const waitingTimeoutMs: number = 30000
  /** 当前组件打开时的账号代次，异步导入后必须再次核对。 */
  const openingGeneration: number = sessionGeneration()
  /** 固定本页公开用户标识，避免共享 Cookie 更换后串用账号。 */
  const openingUserID: number | null = sessionUserID()
  /** 当前流式适配器，关闭及重试时完整销毁。 */
  let adapter: Mpegts.Player | null = null
  /** 每次初始化或释放递增，拒绝旧异步导入和回调。 */
  let revision: number = 0
  /** 当前节点已准备完成，清理过程不再转发媒体事件。 */
  let active: boolean = false
  /** 组件卸载后禁止建立新的媒体连接。 */
  let mounted: boolean = false
  /** 本次连接开始时刻，用于展示真实元数据等待时间。 */
  let startedAt: number = 0
  /** 一次性的加载提示计时器，任何成功或清理都会取消。 */
  let waitingTimer: ReturnType<typeof setTimeout> | null = null
  /** 失败清理前的有效位置，不能被 unload 后的零位置替换。 */
  let recoveryPosition: number | null = null
  /** 区分同一根节点先后发起的全屏操作，旧请求不能退出更新的用户操作。 */
  let fullscreenRequest: number = 0
  /** 同源文件入口保持与音乐和原有阅读器一致。 */
  const fileUrl = computed<string>((): string => `/api/items/${props.item.id}/file`)
  /** 格式来自条目相对路径，不能从无扩展名接口或 stream 关键词猜测。 */
  const format = computed<string>((): string => extension(props.item.relativePath))
  /** MPEG-TS 与 M2TS 在 MSE 下只承诺从头连续播放。 */
  const sequential = computed<boolean>((): boolean => adapted.value && ['TS', 'M2TS'].includes(format.value))
  /** FLV 没有关键帧索引时不承诺跨区间跳转及续播。 */
  const unindexedFlv = computed<boolean>((): boolean => adapted.value && format.value === 'FLV' && !restorable.value)
  /** 快捷跳转只在可恢复且有限时长已就绪时开放。 */
  const canSeek = computed<boolean>((): boolean => restorable.value && metrics.value.duration > 0 && !failure.value)
  /** 显示真实播放路径，而不是宣称不存在的转码。 */
  const modeLabel = computed<string>((): string => adapted.value ? `${format.value} 流式解封装` : '原画直放 · 按需读取')

  /** 仅当前已挂载、已绑定账号的媒体代次可以报告状态。 */
  function current(expected: number = revision): boolean {
    return mounted && active && expected === revision && openingGeneration === sessionGeneration()
  }

  /** 同步页内及父阅读器状态，重复状态不再触发额外更新。 */
  function setStatus(message: string): void {
    status.value = message
    emit('status', message)
  }

  /** 取消一次性的缓冲提示，避免关闭后计时器仍访问组件。 */
  function clearWaitingTimer(): void {
    if (waitingTimer !== null) clearTimeout(waitingTimer)
    waitingTimer = null
  }

  /** 在真实加载或缓冲开始时安排有界提示，不自动重复请求。 */
  function beginWaiting(message: string): void {
    if (!current() || failure.value) return
    waiting.value = true
    setStatus(message)
    if (waitingTimer !== null) return
    const expected: number = revision
    waitingTimer = setTimeout((): void => {
      waitingTimer = null
      if (!current(expected) || !waiting.value) return
      notice.value = '等待时间较长，请检查网络后重新连接视频。'
      console.warn('视频加载等待较久，已提供手动重新连接入口')
    }, waitingTimeoutMs)
  }

  /** 读取当前真实媒体的缓冲区，分离连续可播长度和全片缓冲比例。 */
  function updateMetrics(event?: Event): void {
    const player: HTMLVideoElement | null = video.value
    if (!current() || failure.value || player === null || (event !== undefined && event.currentTarget !== player)) return
    const duration: number = Number.isFinite(player.duration) && player.duration > 0 ? player.duration : 0
    const position: number = Number.isFinite(player.currentTime) ? Math.max(0, player.currentTime) : 0
    let total: number = 0
    let ahead: number = 0
    for (let index: number = 0; index < player.buffered.length; index++) {
      const start: number = player.buffered.start(index)
      const end: number = player.buffered.end(index)
      total += Math.max(0, end - start)
      if (position >= start && position <= end) ahead = Math.max(0, end - position)
    }
    metrics.value = { current: position, duration, ahead, percent: duration > 0 ? Math.min(100, total / duration * 100) : 0, metadataMs: metrics.value.metadataMs }
  }

  /** 有限秒数按播放器时间显示，未知值不能显示 Infinity 或 NaN。 */
  function clock(seconds: number): string {
    const value: number = Math.max(0, Math.floor(Number.isFinite(seconds) ? seconds : 0))
    const hours: number = Math.floor(value / 3600)
    return `${hours > 0 ? `${hours}:` : ''}${String(Math.floor(value / 60) % 60).padStart(hours > 0 ? 2 : 1, '0')}:${String(value % 60).padStart(2, '0')}`
  }

  /** 显示固定中文错误并停止失败连接，禁止输出文件路径和第三方正文。 */
  function fail(message: string): void {
    if (!current() || failure.value) return
    const player: HTMLVideoElement | null = video.value
    recoveryPosition = restorable.value && player !== null && player.readyState >= 1 && Number.isFinite(player.currentTime) ? Math.max(0, player.currentTime) : recoveryPosition
    // 先关闭父级进度门禁，再触发失败连接的 pause 或源清理事件。
    emit('resetting', recoveryPosition)
    failure.value = message
    waiting.value = false
    clearWaitingTimer()
    setStatus('播放失败')
    console.warn('视频播放失败，已显示具体原因和重新连接入口')
    emit('error', message)
    // 失败后的适配器可能仍在读取，只停止本次网络，不保留后台连接。
    try { adapter?.unload() }
    catch { console.warn('失败的视频流停止读取时发生清理异常，关闭时将继续完整回收') }
  }

  /** 浏览器原生错误码分别提示网络、解码和封装问题。 */
  function mediaError(event: Event): void {
    if (!current() || event.currentTarget !== video.value) return
    switch (video.value?.error?.code) {
      case 1: return // 用户取消或清理触发的中止不作为播放故障。
      case 2: fail('视频读取中断，请检查网络与媒体挂载后重新连接。'); return
      case 3: fail('视频数据无法解码，文件可能损坏或编码不受支持。可下载原文件，或使用 H.264 / AAC MP4 副本。'); return
      case 4: fail('当前浏览器不支持此视频封装或编码，或源文件不可读。可下载原文件，或使用 H.264 / AAC MP4 副本。'); return
      default: fail('浏览器未能读取视频，请重新连接；若仍失败，请下载原文件检查格式。')
    }
  }

  /** 销毁本次适配器和源连接，清理过程的 pause 等事件不会写入进度。 */
  function cleanup(): void {
    active = false
    clearWaitingTimer()
    if (adapter !== null) {
      const previous: Mpegts.Player = adapter
      adapter = null
      try { previous.unload() }
      catch { console.warn('视频流停止读取时发生清理异常，继续释放播放器') }
      try { previous.detachMediaElement() }
      catch { console.warn('视频流解除媒体绑定时发生清理异常，继续销毁播放器') }
      try { previous.destroy() }
      catch { console.warn('视频流实例销毁时发生清理异常') }
    }
    const player: HTMLVideoElement | null = video.value
    if (player !== null && document.pictureInPictureElement === player) {
      void document.exitPictureInPicture().catch((): void => { console.warn('视频画中画退出未完成，继续释放媒体源') })
    }
    if (root.value !== null && document.fullscreenElement === root.value) {
      void document.exitFullscreen().catch((): void => { console.warn('视频全屏退出未完成，继续释放媒体源') })
    }
    if (player !== null) { player.pause(); player.removeAttribute('src'); player.load() }
  }

  /** 释放全部媒体资源并废弃异步初始化，父阅读器可在关闭时同步调用。 */
  function release(): void {
    const hadConnection: boolean = active || adapter !== null
    revision++
    cleanup()
    if (hadConnection) console.info('视频播放器已释放，停止媒体读取')
  }

  /** 初始化原生 Range 或按需 MSE 适配，加载代次及账号失效后均不再挂载。 */
  async function initialize(): Promise<void> {
    const expected: number = ++revision
    cleanup()
    failure.value = ''
    notice.value = ''
    waiting.value = true
    adapted.value = false
    restorable.value = true
    mediaReady.value = false
    paused.value = true
    metrics.value = { current: 0, duration: 0, ahead: 0, percent: 0, metadataMs: null }
    nodeKey.value++
    await nextTick()
    if (!mounted || expected !== revision || openingGeneration !== sessionGeneration()) return
    const player: HTMLVideoElement | null = video.value
    if (player === null) return
    active = true
    startedAt = performance.now()
    emit('ready', player)
    emit('restorable', true, true)
    player.playbackRate = playbackRate.value
    player.muted = muted.value
    beginWaiting('正在加载视频…')
    const needsAdapter: boolean = ['FLV', 'TS', 'M2TS'].includes(format.value) && !player.canPlayType(props.item.mime)
    if (!needsAdapter) {
      player.src = fileUrl.value
      console.info('视频播放器已打开，使用鉴权按需读取')
      return
    }
    // 解封装库仅在当前封装需要时下载，普通 MP4 不增加初始脚本开销。
    adapted.value = true
    restorable.value = false
    // FLV须等实际MEDIA_INFO确认关键帧索引，不能先按顺播消费父级自动播放意图。
    emit('restorable', false, format.value !== 'FLV')
    setStatus('正在准备流式播放…')
    await connectMpegts({
      player,
      format: format.value,
      fileUrl: fileUrl.value,
      duration: props.item.duration,
      openingUserID,
      current: (): boolean => current(expected),
      connect: (instance: Mpegts.Player): void => { adapter = instance },
      acceptsEvents: (instance: Mpegts.Player): boolean => current(expected) && !failure.value && adapter === instance,
      fail,
      onIndex: (indexed: boolean): void => {
        restorable.value = indexed
        emit('restorable', indexed, true)
        if (indexed && player.readyState >= 1) emit('loadedmetadata')
      },
    })
  }

  /** 重连前报告本次真实位置，父阅读器使用同一恢复与保存门禁。 */
  function retry(): void {
    if (!mounted || openingGeneration !== sessionGeneration()) return
    const player: HTMLVideoElement | null = video.value
    const position: number | null = failure.value ? recoveryPosition : restorable.value && player !== null && player.readyState >= 1 && Number.isFinite(player.currentTime) ? Math.max(0, player.currentTime) : recoveryPosition
    emit('resetting', position)
    console.info('视频播放器正在重新连接，保留已确认的播放位置')
    void initialize()
  }

  /** 元数据就绪后再让父阅读器恢复位置，不在播放状态尚未知时写入进度。 */
  function metadataLoaded(event?: Event): void {
    if (!current() || failure.value || (event !== undefined && event.currentTarget !== video.value)) return
    mediaReady.value = true
    metrics.value.metadataMs ??= Math.round(performance.now() - startedAt)
    emit('loadedmetadata')
    updateMetrics()
    waiting.value = false
    clearWaitingTimer()
    setStatus('已就绪，点击播放')
  }

  /** 实际可播放时清除等待状态，暂停状态不能误标为正在播放。 */
  function canPlay(event?: Event): void {
    if (!current() || failure.value || (event !== undefined && event.currentTarget !== video.value)) return
    waiting.value = false
    notice.value = ''
    clearWaitingTimer()
    updateMetrics()
    setStatus(video.value?.paused ? '已就绪，点击播放' : '正在播放')
  }

  /** 按媒体事件更新状态及有界指标，并仅转发当前代次的进度事件。 */
  function mediaEvent(event: Event): void {
    if (!current() || failure.value || event.currentTarget !== video.value) return
    updateMetrics()
    switch (event.type) {
      case 'durationchange': emit('durationchange'); break
      case 'timeupdate': emit('timeupdate'); break
      case 'pause':
        paused.value = true
        if (!failure.value) setStatus('已暂停')
        waiting.value = false
        clearWaitingTimer()
        emit('pause')
        break
      case 'playing':
        paused.value = false
        canPlay()
        setStatus('正在播放')
        break
      case 'waiting': if (!video.value?.paused) beginWaiting('缓冲中…'); break
      case 'seeking': beginWaiting('正在跳转…'); break
      case 'seeked': canPlay(); emit('seeked'); break
      case 'ended':
        waiting.value = false
        clearWaitingTimer()
        setStatus('播放结束')
        emit('ended')
        break
      case 'ratechange': playbackRate.value = video.value?.playbackRate ?? 1; break
      case 'play': paused.value = false; break
      case 'volumechange': muted.value = video.value?.muted ?? false; break
    }
  }

  /** 无随机跳转能力的顺播使用明确播放按钮，避免原生进度条误导用户拖动。 */
  async function togglePlayback(): Promise<void> {
    const player: HTMLVideoElement | null = video.value
    const expected: number = revision
    if (!current(expected) || player === null || failure.value) return
    if (!player.paused) { player.pause(); return }
    try { await player.play() }
    catch (error: unknown) {
      if (!current(expected) || (error instanceof DOMException && error.name === 'AbortError')) return
      if (error instanceof DOMException && error.name === 'NotAllowedError') notice.value = '浏览器未允许开始播放，请再次点击播放按钮。'
      else fail('浏览器未能开始播放此视频，请重新连接或下载原文件检查编码。')
    }
  }

  /** 顺播模式仍提供独立静音操作，保持浏览器实际音量状态。 */
  function toggleMuted(): void {
    if (!current() || video.value === null) return
    video.value.muted = !video.value.muted
    muted.value = video.value.muted
  }

  /** 明确的十秒跳转只在当前格式支持续播时开放。 */
  function seekBy(seconds: number): void {
    const player: HTMLVideoElement | null = video.value
    if (!current() || !canSeek.value || player === null) return
    player.currentTime = Math.max(0, Math.min(player.duration, player.currentTime + seconds))
  }

  /** 倍速以有限选项校验，变更不触发媒体重新初始化。 */
  function changeRate(event: Event): void {
    if (!(event.target instanceof HTMLSelectElement)) return
    const value: number = Number(event.target.value)
    if (!current() || !playbackRates.includes(value) || video.value === null) return
    video.value.playbackRate = value
    playbackRate.value = value
  }

  /** 用户手势下切换画中画，拒绝时只给出就近提示。 */
  async function togglePictureInPicture(): Promise<void> {
    const player: HTMLVideoElement | null = video.value
    const expected: number = revision
    if (!current(expected) || player === null || player.readyState < 1) return
    try {
      if (document.pictureInPictureElement === player) await document.exitPictureInPicture()
      else {
        await player.requestPictureInPicture()
        // 关闭或重试可能早于浏览器完成进入，迟到的旧节点必须自行退出。
        if (!current(expected) && document.pictureInPictureElement === player) await document.exitPictureInPicture()
      }
    } catch { if (current(expected)) notice.value = '浏览器未允许画中画，请在视频就绪后再次尝试。' }
  }

  /** 用户手势下切换整个播放器全屏，保留辅助控件与状态。 */
  async function toggleFullscreen(): Promise<void> {
    const container: HTMLElement | null = root.value
    const expected: number = revision
    if (!current(expected) || container === null) return
    const request: number = ++fullscreenRequest
    try {
      if (document.fullscreenElement === container) await document.exitFullscreen()
      else {
        await container.requestFullscreen()
        // 即使进入请求比同步清理晚完成，也不能留下已失效的全屏播放器。
        if (!current(expected) && request === fullscreenRequest && document.fullscreenElement === container) await document.exitFullscreen()
      }
    } catch { if (current(expected)) notice.value = '浏览器未允许全屏，请再次操作或使用原生视频全屏。' }
  }

  /** 返回实际节点给父阅读器沿用已有快照与进度队列。 */
  function getMedia(): HTMLVideoElement | null { return video.value }

  watch((): string => `${props.item.id}:${props.item.relativePath}:${props.item.mime}`, (): void => {
    recoveryPosition = null
    emit('resetting', null)
    void initialize()
  })
  onMounted((): void => {
    mounted = true
    pictureInPictureAvailable.value = document.pictureInPictureEnabled === true && typeof video.value?.requestPictureInPicture === 'function'
    fullscreenAvailable.value = document.fullscreenEnabled === true && typeof root.value?.requestFullscreen === 'function'
    window.addEventListener('session-changing', release)
    void initialize()
  })
  onBeforeUnmount((): void => {
    mounted = false
    release()
    window.removeEventListener('session-changing', release)
  })

  return {
    nodeKey, status, failure, notice, waiting, restorable, adapted, showMetrics, playbackRate, pictureInPictureAvailable,
    fullscreenAvailable, mediaReady, paused, muted, metrics, playbackRates, format, sequential, unindexedFlv, canSeek,
    modeLabel, updateMetrics, clock, mediaError, metadataLoaded, canPlay, mediaEvent, togglePlayback, toggleMuted,
    seekBy, changeRate, togglePictureInPicture, toggleFullscreen, getMedia, release, retry,
  }
}
