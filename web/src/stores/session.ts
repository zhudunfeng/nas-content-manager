/** 当前页面的账号会话代次，不保存密码、令牌或其他认证材料。 */
let generation: number = 0
/** 本页绑定的公开账号编号，用于拒绝其他标签页换 Cookie 后的旧账号请求。 */
let userID: number | null = null

/** 跨标签页的账号切换通知键，只写入随机事件编号。 */
export const sessionChangeKey: string = 'qiku-session-change'

/** 读取请求与阅读器应绑定的当前账号代次。 */
export function sessionGeneration(): number { return generation }

/** 绑定服务端已经验证的公开账号编号，不保存任何 Cookie。 */
export function bindSessionUser(id: number | null): void { userID = id }

/** 读取本页不可被其他标签页 Cookie 变更隐式替换的账号编号。 */
export function sessionUserID(): number | null { return userID }

/** 废弃旧账号的读取和进度队列，在组件卸载前同步通知阅读器停止写入。 */
export function invalidateSession(): void {
  generation++
  window.dispatchEvent(new Event('session-changing'))
}

/** 拒绝迟到的旧账号结果，防止旧响应覆盖新登录或触发新账号退出。 */
export function assertCurrentSession(expected: number): void {
  if (expected !== generation) throw new DOMException('账号会话已切换', 'AbortError')
}

/** 通知其他标签页共享 Cookie 已变化，不传播任何用户资料或秘密。 */
export function broadcastSessionChange(): void {
  try {
    localStorage.setItem(sessionChangeKey, `${Date.now()}-${crypto.getRandomValues(new Uint32Array(1))[0]}`)
  } catch {
    // 禁用存储时仍由服务端会话校验保障权限；本页代次隔离继续有效。
    console.warn('浏览器未允许跨标签页账号切换通知')
  }
}
