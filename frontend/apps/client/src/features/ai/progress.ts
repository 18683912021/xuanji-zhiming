const progress: Record<string, [general: string, reading: string]> = {
  astrologer: ['观澜正在梳理你提到的星象线索…', '观澜正在查看星盘与相关相位…'],
  tarot: ['拾光正在梳理你想问的事…', '拾光正在查看这次的牌位与牌意…'],
  diviner: ['问舟正在梳理问题里的线索…', '问舟正在对照本次结果和你的问题…'],
  dream: ['夜语正在整理你提到的片段…', '夜语正在对照梦里的画面和醒来时的感受…'],
  report: ['知微正在查阅这个问题的资料…', '知微正在核对这份记录里的依据…'],
}

export function roleProgress(role?: string, reading = false) {
  return progress[role || '']?.[reading ? 1 : 0] || '正在查看这次提问里的线索…'
}
