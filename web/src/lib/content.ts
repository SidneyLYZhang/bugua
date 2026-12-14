import hexagramData from '@data/hexagrams.json'
import notesData from '@data/notes.json'
import wordsData from '@data/words.json'
import historyText from '../content/history/中国占卜历史小传.md?raw'
import timelineText from '../content/history/年表与术语对照.md?raw'
import sourcesText from '../content/history/征引文献台账.md?raw'

export interface YaoEntry {
  name: string
  text: string
  xiang: string
}

export interface Hexagram {
  index: number
  file: string
  name: string
  fullName: string
  symbol: string
  upper: string
  lower: string
  upperNature: string
  lowerNature: string
  lines: number[]
  judgment: string
  tuan: string
  xiang: string
  yao: YaoEntry[]
  wenyan: string
  raw: string
}

export interface NoteEntry {
  id: string
  file: string
  section: string
  paragraph: number
  quote: string
  source: string
  source_ref: string
  source_url: string
  note: string
  note_translation: string
  quote_translation: string
  text_variant: string
  tags: string[]
  status: string
}

export interface WordReading {
  pinyin: string
  context: string
  meaning: string
}

export interface WordEntry {
  char: string
  traditional: string
  level: string
  types: string[]
  readings: WordReading[]
  dict: {
    modern: string
    shuowen: string
    kangxi: string
    excerpt: boolean
    truncated: boolean
  }
  note: string
  source_url: string
  status: string
  bucket: string
  seq: number
  freq: number
  batch: string
  file: string
  n_files: number
  context: string
}

export const hexagrams = hexagramData as Hexagram[]
export const notes = notesData as NoteEntry[]
export const words = (wordsData as { entries: WordEntry[] }).entries

const treatiseModules = import.meta.glob('../content/treatises/*.md', {
  query: '?raw', import: 'default', eager: true,
}) as Record<string, string>

const treatiseInfo = [
  ['The_Great_Treatise.md', 'xici', '系辞', '总论《易》的义理、筮法与圣人作《易》之旨，分上、下两篇。'],
  ['Treatise_on_the_Trigrams.md', 'shuogua', '说卦', '陈说八卦的德性、方位、人伦与万物取象。'],
  ['Sequence_of_the_Hexagrams.md', 'xugua', '序卦', '说明六十四卦排列次序与前后相承之理。'],
  ['Miscellaneous_Notes_on_the_Hexagrams.md', 'zagua', '杂卦', '以两两对举的方式总论六十四卦卦义。'],
] as const

export const treatises = treatiseInfo.map(([file, id, title, description]) => ({
  id, file, title, description,
  raw: treatiseModules[`../content/treatises/${file}`],
}))

const methodModules = import.meta.glob('../content/methods/*.md', {
  query: '?raw', import: 'default', eager: true,
}) as Record<string, string>

export const methodTexts = {
  coin: methodModules['../content/methods/铜钱法.md'],
  yarrow: methodModules['../content/methods/揲蓍法.md'],
}

export const historyContent = { historyText, timelineText, sourcesText }

export function getHexagram(index: number) {
  return hexagrams[index - 1]
}

export function getHexagramByLines(lines: number[]) {
  const key = lines.join('')
  return hexagrams.find((hex) => hex.lines.join('') === key)
}

export function getNotesForFile(file: string) {
  return notes.filter((note) => note.file === file)
}

export function getNoteForSection(file: string, section: string) {
  return notes.find((note) => note.file === file && note.section === section)
}

export function lineName(lines: number[], index: number) {
  const number = lines[index] === 1 ? '九' : '六'
  const positions = ['初', '二', '三', '四', '五', '上']
  return index === 0 || index === 5
    ? `${positions[index]}${number}`
    : `${number}${positions[index]}`
}

export const trigramInfo = [
  { name: '乾', nature: '天', symbol: '☰', lines: [1, 1, 1], quality: '健' },
  { name: '兑', nature: '泽', symbol: '☱', lines: [1, 1, 0], quality: '悦' },
  { name: '离', nature: '火', symbol: '☲', lines: [1, 0, 1], quality: '丽' },
  { name: '震', nature: '雷', symbol: '☳', lines: [1, 0, 0], quality: '动' },
  { name: '巽', nature: '风', symbol: '☴', lines: [0, 1, 1], quality: '入' },
  { name: '坎', nature: '水', symbol: '☵', lines: [0, 1, 0], quality: '陷' },
  { name: '艮', nature: '山', symbol: '☶', lines: [0, 0, 1], quality: '止' },
  { name: '坤', nature: '地', symbol: '☷', lines: [0, 0, 0], quality: '顺' },
]
