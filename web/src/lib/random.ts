export interface ParticipantGesture {
  clientX: number
  clientY: number
  pointerType?: string
}

let actionCount = 0

function fallbackDigest(input: string) {
  const output = new Uint8Array(32)
  for (let lane = 0; lane < 4; lane += 1) {
    let hash = (2166136261 ^ (lane * 2654435761)) >>> 0
    for (let i = 0; i < input.length; i += 1) {
      hash ^= input.charCodeAt(i)
      hash = Math.imul(hash, 16777619) >>> 0
    }
    for (let j = 0; j < 8; j += 1) {
      hash ^= hash >>> 13
      hash = Math.imul(hash, 1274126177) >>> 0
      output[lane * 8 + j] = hash & 255
      hash = (hash + j + lane) >>> 0
    }
  }
  return output
}

export async function participatoryBytes(gesture: ParticipantGesture, purpose: string) {
  actionCount += 1
  const secure = new Uint32Array(4)
  crypto.getRandomValues(secure)
  const seed = [
    purpose, actionCount, Date.now(), performance.now(), gesture.clientX, gesture.clientY,
    gesture.pointerType || 'keyboard', ...secure,
  ].join('|')
  if (crypto.subtle) {
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(seed))
    return new Uint8Array(digest)
  }
  return fallbackDigest(seed)
}

export async function participatoryCoinToss(gesture: ParticipantGesture, tossIndex: number) {
  const bytes = await participatoryBytes(gesture, `coin-${tossIndex}`)
  const coins = [0, 1, 2].map((index) => ((bytes[index] & 1) === 1 ? '背' : '字') as '字' | '背')
  const value = coins.reduce<number>((sum, coin) => sum + (coin === '背' ? 3 : 2), 0) as 6 | 7 | 8 | 9
  return { coins, value, at: new Date().toISOString() }
}

export async function participatorySplit(gesture: ParticipantGesture, start: number, line: number, change: number) {
  const bytes = await participatoryBytes(gesture, `yarrow-${line}-${change}-${start}`)
  const number = new DataView(bytes.buffer).getUint32(0, false)
  return 1 + Math.floor((number / 4294967296) * (start - 2))
}
