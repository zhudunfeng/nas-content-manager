/** SHA-256 每轮使用的固定常量，按标准算法的无符号 32 位运算处理。 */
const rounds: Uint32Array = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
])

/** 对单个无符号字执行循环右移。 */
function rotate(value: number, bits: number): number { return (value >>> bits) | (value << (32 - bits)) }

/** 计算一份有界分片的 SHA-256，在普通 HTTP 与 Web Worker 中均可执行。 */
export function sha256Bytes(input: Uint8Array): string {
  const padded: Uint8Array = new Uint8Array(Math.ceil((input.byteLength + 9) / 64) * 64)
  padded.set(input)
  padded[input.byteLength] = 0x80
  const view: DataView = new DataView(padded.buffer)
  const bits: number = input.byteLength * 8
  view.setUint32(padded.byteLength - 8, Math.floor(bits / 0x100000000))
  view.setUint32(padded.byteLength - 4, bits >>> 0)
  const state: Uint32Array = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19])
  const words: Uint32Array = new Uint32Array(64)
  for (let block: number = 0; block < padded.byteLength; block += 64) {
    for (let index: number = 0; index < 16; index++) words[index] = view.getUint32(block + index * 4)
    for (let index: number = 16; index < 64; index++) {
      const x: number = words[index - 15]
      const y: number = words[index - 2]
      const first: number = rotate(x, 7) ^ rotate(x, 18) ^ (x >>> 3)
      const second: number = rotate(y, 17) ^ rotate(y, 19) ^ (y >>> 10)
      words[index] = (words[index - 16] + first + words[index - 7] + second) >>> 0
    }
    let [a, b, c, d, e, f, g, h]: number[] = Array.from(state)
    for (let index: number = 0; index < 64; index++) {
      const sum: number = rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25)
      const choose: number = (e & f) ^ (~e & g)
      const first: number = (h + sum + choose + rounds[index] + words[index]) >>> 0
      const second: number = ((rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0
      h = g; g = f; f = e; e = (d + first) >>> 0; d = c; c = b; b = a; a = (first + second) >>> 0
    }
    const result: number[] = [a, b, c, d, e, f, g, h]
    for (let index: number = 0; index < 8; index++) state[index] = (state[index] + result[index]) >>> 0
  }
  return Array.from(state, (word: number): string => word.toString(16).padStart(8, '0')).join('')
}
