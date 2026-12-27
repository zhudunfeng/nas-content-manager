/** 可以手动组织为合集的三种媒体类型。 */
export type AlbumType = 'video' | 'image' | 'comic'
/** 当前账号拥有的同类型媒体合集。 */
export interface MediaAlbum {
  /** 合集编号。 */ id: number
  /** 用户命名的合集名称。 */ name: string
  /** 创建后固定的媒体类型。 */ type: AlbumType
  /** 改名时用于防止覆盖的修订号。 */ revision: number
  /** 当前账号可以访问且未进入回收站的成员数量。 */ itemCount: number
  /** 已授权的代表封面地址，空合集为空字符串。 */ coverUrl: string
  /** 指定内容是否已经在此合集，未指定内容时为 false。 */ containsItem: boolean
  /** 创建时间。 */ createdAt: string
  /** 最近修改时间。 */ updatedAt: string
}
