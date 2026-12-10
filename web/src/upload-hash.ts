/** 单次哈希最多处理 16 MiB 的分片或有界清单，不接受整部大文件。 */
const maxHashBytes: number = 16 * 1024 ** 2

/** 在可中止的独立 Worker 内计算有界 Blob 摘要，HTTP 无需 WebCrypto。 */
export async function hashUploadBlob(blob: Blob, signal: AbortSignal): Promise<string> {
  if (blob.size > maxHashBytes) throw new Error('单次校验超过分片预算')
  if (signal.aborted) throw new DOMException('上传已暂停', 'AbortError')
  const buffer: ArrayBuffer = await blob.arrayBuffer()
  if (signal.aborted) throw new DOMException('上传已暂停', 'AbortError')
  return new Promise<string>((resolve: (hash: string) => void, reject: (reason: Error) => void): void => {
    const worker: Worker = new Worker(new URL('./upload-hash.worker.ts', import.meta.url), { type: 'module' })
    let settled: boolean = false
    /** 结束当前 Worker 并解除中止监听，所有分支统一回收。 */
    function finish(error?: Error, hash?: string): void {
      if (settled) return
      settled = true
      worker.terminate()
      signal.removeEventListener('abort', abort)
      if (error) reject(error)
      else resolve(hash || '')
    }
    /** 暂停或切换账号时立即终止计算。 */
    function abort(): void { finish(new DOMException('上传已暂停', 'AbortError')) }
    signal.addEventListener('abort', abort, { once: true })
    worker.onmessage = (event: MessageEvent<{ hash?: string; error?: string }>): void => {
      if (event.data.hash && /^[0-9a-f]{64}$/.test(event.data.hash)) finish(undefined, event.data.hash)
      else finish(new Error(event.data.error || '分片校验未返回有效摘要'))
    }
    worker.onerror = (): void => { finish(new Error('无法启动文件校验，请检查浏览器并重试')) }
    worker.postMessage(buffer, [buffer])
  })
}
