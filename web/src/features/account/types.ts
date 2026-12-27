/** 家庭共享账号角色。 */
export type UserRole = 'admin' | 'viewer'
/** 当前登录账号的安全身份。 */
export interface User {
  /** 用户编号。 */ id: number
  /** 账户名称。 */ username: string
  /** 管理员或只读成员。 */ role: UserRole
}
/** 仅管理员可读取和修改的家庭账号资料。 */
export interface ManagedUser extends User {
  /** 是否禁止登录。 */ disabled: boolean
  /** 明确授权的媒体库编号；成员空数组表示无权限。 */ libraryIds: number[]
  /** 防止过时管理表单覆盖新修改的修订。 */ revision: number
}
/** 公开的有限会话元数据，不含 bearer 凭据或原始客户端信息。 */
export interface AccountSession {
  /** 独立随机公开编号。 */ id: string
  /** 是否为实际 Cookie 对应的当前会话。 */ current: boolean
  /** 浏览器类别，仅为提示。 */ clientBrowser: 'unknown' | 'chrome' | 'edge' | 'firefox' | 'safari' | 'opera' | 'other'
  /** 操作系统类别，仅为提示。 */ clientOS: 'unknown' | 'windows' | 'macos' | 'linux' | 'android' | 'ios' | 'other'
  /** 实际创建时间；历史未知值为空。 */ createdAt: string | null
  /** 精确到期时间。 */ expiresAt: string
}
/** 一批有界会话结果；空批次仍可能允许继续。 */
export interface AccountSessionPage {
  /** 单独固定的真实当前会话。 */ currentSession: AccountSession
  /** 仅本批其他有效会话。 */ items: AccountSession[]
  /** 最后消费原始行的游标，末批为空。 */ nextCursor: string | null
}
