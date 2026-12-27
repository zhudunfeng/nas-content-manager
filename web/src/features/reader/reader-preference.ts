/** 安全读取设备阅读偏好，存储整体不可用时也不得阻断阅读器初始化。 */
export function readReaderPreference(key: string): string | null {
  try { return localStorage.getItem(key) }
  catch (error: unknown) {
    console.warn('阅读偏好暂不可读取，本次使用默认设置')
    return null
  }
}
