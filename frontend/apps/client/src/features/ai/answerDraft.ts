import { ref } from 'vue'

type Segmenter = { segment: (text: string) => Iterable<{ segment: string }> }
const SegmenterClass = typeof Intl !== 'undefined' && (Intl as typeof Intl & {
  Segmenter?: new (locale: string, options: { granularity: string }) => Segmenter
}).Segmenter
const segmenter = SegmenterClass ? new SegmenterClass('zh', { granularity: 'grapheme' }) : undefined

function graphemes(text: string) {
  if (segmenter) return Array.from(segmenter.segment(text), part => part.segment)
  const parts: string[] = []
  for (const char of text) {
    const last = parts[parts.length - 1]
    if (last && (/[\u0300-\u036f\ufe00-\ufe0f\u20e3]/u.test(char) || /[🏻-🏿]/u.test(char)
      || char === '\u200d' || last.endsWith('\u200d') || (/^[🇦-🇿]$/u.test(last) && /^[🇦-🇿]$/u.test(char))))
      parts[parts.length - 1] += char
    else parts.push(char)
  }
  return parts
}

export function useAnswerDraft(reduced: () => boolean) {
  const id = ref(''), visible = ref(''), announcement = ref('')
  let full = '', announced = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  function clear() {
    clearTimeout(timer)
    timer = undefined
    id.value = visible.value = announcement.value = full = ''
    announced = 0
  }
  function start(message: string, existing = '') {
    clear()
    id.value = message
    visible.value = full = existing
    announced = existing.length
  }
  function draw() {
    timer = undefined
    const backlog = full.slice(visible.value.length)
    if (!backlog) return
    visible.value += reduced() ? backlog : graphemes(backlog).slice(0, backlog.length > 90 ? 18 : 6).join('')
    const sentence = visible.value.slice(announced).match(/^[\s\S]*[。！？.!?\n]/u)?.[0]
    if (sentence) { announcement.value = sentence; announced += sentence.length }
    if (visible.value !== full) timer = setTimeout(draw, 40)
  }
  function append(text: string) {
    full += text
    if (!timer) draw()
  }
  function freeze() { clearTimeout(timer); timer = undefined; full = visible.value }
  return { id, visible, announcement, start, append, freeze, clear }
}
