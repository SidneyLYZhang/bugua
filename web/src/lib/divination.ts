import { getHexagramByLines, lineName, getNoteForSection } from './content'
import type { Hexagram, NoteEntry } from './content'

export type DivinationMethod = 'coin' | 'yarrow'

export interface CoinToss {
  coins: Array<'字' | '背'>
  value: 6 | 7 | 8 | 9
  at: string
}

export interface YarrowChange {
  lineIndex: number
  changeIndex: number
  start: number
  left: number
  right: number
  leftAfterHang: number
  rightAfterHang: number
  leftRemainder: number
  rightRemainder: number
  removed: number
  remaining: number
}

export interface ReadingTarget {
  hex: Hexagram
  section: string
  title: string
  text: string
  xiang?: string
  primary: boolean
  note?: NoteEntry
}

export interface Reading {
  values: number[]
  original: Hexagram
  changed: Hexagram
  changedLines: number[]
  moving: number[]
  targets: ReadingTarget[]
  rule: string
}

export const valueInfo = {
  6: { name: '老阴', yinYang: '阴', moving: true, description: '阴爻发动，由阴转阳' },
  7: { name: '少阳', yinYang: '阳', moving: false, description: '阳爻安静，不发生变化' },
  8: { name: '少阴', yinYang: '阴', moving: false, description: '阴爻安静，不发生变化' },
  9: { name: '老阳', yinYang: '阳', moving: true, description: '阳爻发动，由阳转阴' },
} as const

export function remainderOfFour(value: number) {
  return value % 4 === 0 ? 4 : value % 4
}

export function calculateYarrowChange(
  start: number,
  left: number,
  lineIndex: number,
  changeIndex: number,
): YarrowChange {
  const right = start - left
  if (left < 1 || right < 2) throw new Error('分二后，左堆至少一根，右堆至少两根。')
  const leftAfterHang = left
  const rightAfterHang = right - 1
  const leftRemainder = remainderOfFour(leftAfterHang)
  const rightRemainder = remainderOfFour(rightAfterHang)
  const removed = 1 + leftRemainder + rightRemainder
  const remaining = start - removed
  const validRemoved = changeIndex === 0 ? [5, 9] : [4, 8]
  if (!validRemoved.includes(removed)) throw new Error('本变取出数未通过校验，请重新分二。')
  return {
    lineIndex, changeIndex, start, left, right, leftAfterHang, rightAfterHang,
    leftRemainder, rightRemainder, removed, remaining,
  }
}

function makeTarget(hex: Hexagram, section: string, primary: boolean): ReadingTarget {
  if (section === '卦辞') {
    return {
      hex, section, primary, title: `${hex.name}卦·卦辞`, text: hex.judgment,
      note: getNoteForSection(hex.file, '卦辞'),
    }
  }
  const yao = hex.yao.find((entry) => entry.name === section)
  if (!yao) throw new Error(`未找到${hex.name}卦${section}`)
  return {
    hex, section, primary, title: `${hex.name}卦·${section}`, text: yao.text, xiang: yao.xiang,
    note: getNoteForSection(hex.file, `爻辞·${section}`),
  }
}

export function buildReading(values: number[]): Reading {
  if (values.length !== 6 || values.some((value) => ![6, 7, 8, 9].includes(value))) {
    throw new Error('请提供从初爻到上爻的六个六、七、八、九数值。')
  }
  const originalLines = values.map((value) => value === 7 || value === 9 ? 1 : 0)
  const changedLines = values.map((value, index) => {
    if (value === 6) return 1
    if (value === 9) return 0
    return originalLines[index]
  })
  const original = getHexagramByLines(originalLines)
  const changed = getHexagramByLines(changedLines)
  if (!original || !changed) throw new Error('卦象索引失败。')
  const moving = values.flatMap((value, index) => value === 6 || value === 9 ? [index] : [])
  const still = values.flatMap((value, index) => value === 7 || value === 8 ? [index] : [])
  let targets: ReadingTarget[] = []
  let rule = ''

  if (moving.length === 0) {
    targets = [makeTarget(original, '卦辞', true)]
    rule = '六爻皆静：主读本卦卦辞，不另立变卦。'
  } else if (moving.length === 1) {
    targets = [makeTarget(original, lineName(originalLines, moving[0]), true)]
    rule = '一个动爻：主读本卦该动爻的爻辞。'
  } else if (moving.length === 2) {
    targets = moving.map((index) => makeTarget(original, lineName(originalLines, index), index === moving[1]))
    rule = '两个动爻：两条爻辞都读，以位置较高者为主。'
  } else if (moving.length === 3) {
    targets = [makeTarget(original, '卦辞', true), makeTarget(changed, '卦辞', true)]
    rule = '三个动爻：合读本卦与变卦的卦辞。'
  } else if (moving.length === 4) {
    targets = still.map((index) => makeTarget(changed, lineName(changedLines, index), index === still[0]))
    rule = '四个动爻：读变卦中两个静爻，以位置较低者为主。'
  } else if (moving.length === 5) {
    targets = [makeTarget(changed, lineName(changedLines, still[0]), true)]
    rule = '五个动爻：读变卦中唯一静爻的爻辞。'
  } else if (original.index === 1) {
    targets = [makeTarget(original, '用九', true)]
    rule = '六爻皆动：乾卦主读用九。'
  } else if (original.index === 2) {
    targets = [makeTarget(original, '用六', true)]
    rule = '六爻皆动：坤卦主读用六。'
  } else {
    targets = [makeTarget(changed, '卦辞', true)]
    rule = '六爻皆动：除乾、坤外，主读变卦卦辞。'
  }
  return { values, original, changed, changedLines, moving, targets, rule }
}

export function readingAsText(reading: Reading, question: string, method: DivinationMethod) {
  const methodName = method === 'coin' ? '铜钱摇卦' : '蓍草揲蓍'
  const positions = ['初爻', '二爻', '三爻', '四爻', '五爻', '上爻']
  return [
    '观易·占筮记录',
    `时间：${new Date().toLocaleString('zh-CN')}`,
    `方法：${methodName}`,
    `所问：${question || '未填写'}`,
    `六爻（自下而上）：${reading.values.join('、')}`,
    `本卦：第${reading.original.index}卦 ${reading.original.fullName}`,
    `动爻：${reading.moving.length ? reading.moving.map((i) => positions[i]).join('、') : '无'}`,
    `变卦：${reading.moving.length ? `第${reading.changed.index}卦 ${reading.changed.fullName}` : '六爻皆静'}`,
    `主读规则：${reading.rule}`,
    '',
    ...reading.targets.flatMap((target) => [
      `【${target.title}${target.primary ? '·主读' : '·参读'}】`,
      target.text,
      target.xiang ? `小象：${target.xiang}` : '',
      target.note?.quote_translation ? `原句直译：${target.note.quote_translation}` : '',
      '',
    ]),
    '说明：本记录用于传统文献研读与自我反思，不构成科学预测或专业决策建议。',
  ].filter((line) => line !== undefined).join('\n')
}
