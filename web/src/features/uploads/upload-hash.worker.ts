import { sha256Bytes } from './upload-sha256'

/** 后台仅接收单片或有界清单的字节，避免阻塞上传界面。 */
self.onmessage = (event: MessageEvent<ArrayBuffer>): void => {
  try { self.postMessage({ hash: sha256Bytes(new Uint8Array(event.data)) }) }
  catch { self.postMessage({ error: '文件分片校验计算失败，请重试' }) }
}
