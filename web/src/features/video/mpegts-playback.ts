import type Mpegts from 'mpegts.js'
import { streamTraceHeaders } from '../../utils/api'

interface MpegtsPlaybackOptions {
  /** 浏览器实际播放的媒体节点。 */
  player: HTMLVideoElement
  /** 由条目识别出的文件格式。 */
  format: string
  /** 已鉴权的原文件接口。 */
  fileUrl: string
  /** 由服务器探测得到的时长，单位秒。 */
  duration: number
  /** 本页打开播放器时绑定的公开用户标识。 */
  openingUserID: number | null
  /** 本次连接与会话是否仍有效。 */
  current(): boolean
  /** 在挂载前将适配器所有权交给播放器。 */
  connect(instance: Mpegts.Player): void
  /** 仅当前成功挂载的适配器可以发出状态通知。 */
  acceptsEvents(instance: Mpegts.Player): boolean
  /** 向播放器发布受控的诊断信息。 */
  fail(message: string): void
  /** FLV 关键帧索引检测结果。 */
  onIndex(indexed: boolean): void
}

/** 判断流式错误中的 HTTP 状态，绝不展示原始 URL、响应和错误正文。 */
function httpStatus(info: unknown): number | null {
  if (typeof info !== 'object' || info === null || !('code' in info)) return null
  return typeof info.code === 'number' && Number.isInteger(info.code) ? info.code : null
}

/** 仅在需要解封装时载入浏览器适配器，沿用同源读取和有界缓冲。 */
export async function connectMpegts(options: MpegtsPlaybackOptions): Promise<void> {
  const { player, format, fileUrl, duration, openingUserID, fail } = options
  try {
    const { default: mpegts } = await import('mpegts.js')
    if (!options.current()) return
    if (!mpegts.isSupported()) {
      fail(`当前浏览器不支持 ${format} 流式解封装，请下载原文件或使用 H.264 / AAC MP4 副本。`)
      return
    }
    // 第三方日志可能携带源地址，关闭其原始日志并保留本组件中文诊断。
    mpegts.LoggingControl.applyConfig({
      // 禁止通过总开关输出全部原始日志。
      enableAll: false,
      // 关闭包含请求细节的调试日志。
      enableDebug: false,
      // 关闭解封装的逐帧详细日志。
      enableVerbose: false,
      // 关闭第三方信息日志。
      enableInfo: false,
      // 第三方警告由本组件固定中文提示替代。
      enableWarn: false,
      // 第三方错误只通过受控事件映射显示。
      enableError: false,
    })
    // 解封装库逐次读取此头对象；每次连接使用新 trace，同时保留固定账号绑定。
    const headers: Record<string, string> = streamTraceHeaders()
    if (openingUserID !== null) headers['X-Qiku-User-ID'] = String(openingUserID)
    const instance: Mpegts.Player = mpegts.createPlayer({
      // MPEG-TS 解封装器同时识别 188 字节 TS 和 192 字节 M2TS。
      type: format === 'FLV' ? 'flv' : 'mpegts',
      // 视频来自既有同源鉴权接口，不接受外部 URL。
      url: fileUrl,
      // 本地文件为点播，不将静态 TS 伪装成直播。
      isLive: false,
      // TS 无全片时长元数据时沿用服务端探测值，单位为毫秒。
      duration: Number.isFinite(duration) && duration > 0 ? duration * 1000 : undefined,
      // 同源文件不依赖跨域媒体权限。
      cors: false,
      // 继承当前页面会话 Cookie，并同时绑定打开时的公开账号。
      withCredentials: true,
    }, {
      // 默认主线程适配，避免新增未受控 Worker 生命周期。
      enableWorker: false,
      // MSE 同样由当前组件直接拥有及回收。
      enableWorkerForMSE: false,
      // 保留小型流式暂存，平衡网络抖动与内存。
      enableStashBuffer: true,
      // 初始暂存限制为 128 KiB。
      stashInitialSize: 128 * 1024,
      // 缓冲足够后主动停止读取，不整片预下载。
      lazyLoad: true,
      // 前向缓冲目标为三十秒，实际以分片边界为准。
      lazyLoadMaxDuration: 30,
      // 剩余十秒后继续按需读取。
      lazyLoadRecoverDuration: 10,
      // 自动回收已播过的 SourceBuffer，避免长片无限积累。
      autoCleanupSourceBuffer: true,
      // 后向缓冲超过六十秒时触发清理。
      autoCleanupMaxBackwardDuration: 60,
      // 清理后只保留最近三十秒已播数据。
      autoCleanupMinBackwardDuration: 30,
      // FLV 存在关键帧索引时使用鉴权 HTTP Range 跳转。
      seekType: 'range',
      // 初次请求也明确使用 Range，保持原文件字节服务语义。
      rangeLoadZeroStart: true,
      // 禁止复用跳转后的地址，后续请求仍走原鉴权接口。
      reuseRedirectedURL: false,
      // 绑定本页打开时的公开账号身份。
      headers,
    })
    options.connect(instance)
    instance.on(mpegts.Events.ERROR, (type: string, detail: string, info: unknown): void => {
      if (!options.acceptsEvents(instance)) return
      const code: number | null = httpStatus(info)
      if (code === 401) { window.dispatchEvent(new Event('session-expired')); return }
      if (code === 403 || code === 404) { fail('视频已不可访问，请检查账号授权、媒体是否被移动或回收。'); return }
      if (code === 503) { fail('媒体读取连接暂时繁忙，请稍后重新连接视频。'); return }
      if (detail === mpegts.ErrorDetails.NETWORK_TIMEOUT) { fail('读取视频超时，请检查网络后重新连接。'); return }
      if (type === mpegts.ErrorTypes.NETWORK_ERROR) { fail('视频流读取中断，请检查网络与文件后重新连接。'); return }
      if (detail === mpegts.ErrorDetails.MEDIA_CODEC_UNSUPPORTED || detail === mpegts.ErrorDetails.MEDIA_FORMAT_UNSUPPORTED) { fail('当前浏览器无法解码此视频流，请下载原文件或使用 H.264 / AAC MP4 副本。'); return }
      fail('视频流解封装失败，文件可能损坏或编码不受支持。可下载原文件检查。')
    })
    instance.on(mpegts.Events.MEDIA_INFO, (info: unknown): void => {
      // 失败连接卸载期间可能迟到 MEDIA_INFO，不能重新打开进度恢复门禁。
      if (!options.acceptsEvents(instance) || format !== 'FLV') return
      const indexed: boolean = typeof info === 'object' && info !== null && 'hasKeyframesIndex' in info && info.hasKeyframesIndex === true
      options.onIndex(indexed)
    })
    instance.attachMediaElement(player)
    instance.load()
    console.info('视频流式解封装已启用，按需读取并回收已播缓冲')
  } catch {
    if (options.current()) fail('流式播放器初始化失败，请重新连接；若仍失败，请下载原文件检查格式。')
  }
}
