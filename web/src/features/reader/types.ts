/** TXT 解析结果。 */
export interface TextBook {
  /** 书名。 */ title: string
  /** 正文段落。 */ paragraphs: string[]
  /** 章节及起始段落。 */ chapters: { /** 章节名称。 */ title: string; /** 起始段落。 */ index: number }[]
  /** 是否因安全限额而截断。 */ truncated: boolean
}
