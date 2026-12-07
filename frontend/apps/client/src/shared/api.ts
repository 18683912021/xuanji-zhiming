/// <reference types="vite/client" />
import { sseFrames, utf8Lines } from './sse'

import { shallowRef, watch, type ShallowRef } from 'vue'
import { localStore, readStorage } from './storage'

let origin = (import.meta.env.VITE_XUANJI_API_ORIGIN || '').replace(/\/$/, '')
let useBackend = import.meta.env.VITE_XUANJI_MODE !== 'mock'
// #ifdef MP-WEIXIN
const device = uni.getDeviceInfo()
const release = uni.getAccountInfoSync().miniProgram.envVersion === 'release'
if (!origin && !release && device.platform === 'devtools') origin = 'http://127.0.0.1:8000'
const remoteHttps = /^https:\/\//i.test(origin) && !/^https:\/\/(localhost|127\.|\[::1\])/i.test(origin)
if (!release) useBackend = useBackend && (device.platform === 'devtools' ? Boolean(origin) : remoteHttps)
// #endif
export const live = useBackend
export const publicAssetUrl = (path: string) => origin ? origin + path : ''
const tokenKey = 'xuanji:client:api-token'

export interface Identity {
  id: string
  display_name: string
  username: string | null
  email: string | null
  is_guest: boolean
  wechat_linked: boolean
  password_set: boolean
  is_admin: boolean
  details?: Record<string, unknown>
}
interface SessionResult {
  account: Identity
  access_token: string | null
  handoff_reading_id?: string | null
  invitation?: 'credited' | 'inactive' | 'existing' | null
}
export const identity = shallowRef<Identity | null>(null)
let initialization: Promise<void> | undefined
let guestRequest: Promise<Identity> | undefined
let sessionRevision = 0
let restoring = false
// #ifdef MP-WEIXIN
const wechatAutoSignInKey = 'xuanji:client:wechat-auto-sign-in-off'
let wechatAutoSignInOff = readStorage(wechatAutoSignInKey, false)
let wechatInvite: string | undefined
// #endif

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message)
  }
}

export function apiMessage(error: unknown) {
  return error instanceof ApiError ? error.message : '服务暂时不可用，请稍后再试。'
}

export function requestId(): string {
  // Unpredictability is not required for a client idempotency identifier.
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (part) => {
    const n = Math.floor(Math.random() * 16)
    return (part === 'x' ? n : 8 + (n & 3)).toString(16)
  })
}

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'
interface RequestOptions { method?: Method; body?: object; key?: string; anonymous?: boolean }

function endpoint(path: string) {
  // #ifdef MP-WEIXIN
  if (!origin)
    throw new ApiError(0, 'missing_origin', '请配置小程序的 HTTPS API 地址。')
  // #endif
  return origin + '/api/v1' + path
}

function headers(options: RequestOptions, stream = false) {
  const result: Record<string, string> = {
    Accept: stream ? 'text/event-stream' : 'application/json',
  }
  if (options.body) result['Content-Type'] = 'application/json'
  if (options.key) result['Idempotency-Key'] = options.key
  // #ifdef MP-WEIXIN
  const token = readStorage(tokenKey, '')
  if (token && !options.anonymous) result.Authorization = 'Bearer ' + token
  // #endif
  return result
}

function failure(status: number, body: unknown): ApiError {
  const detail = (body as { error?: { message?: string; code?: string } } | null)?.error
  return new ApiError(status, detail?.code || 'request_failed', detail?.message || '服务请求失败，请稍后再试。')
}

function checkSession(error: ApiError, revision: number) {
  if (revision === sessionRevision && error.status === 401
    && ['session_expired', 'invalid_token', 'session_required'].includes(error.code)) {
    clearIdentity()
  }
  return error
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = endpoint(path)
  const revision = sessionRevision
  // #ifdef H5
  {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 15000)
    try {
      const res = await fetch(url, {
        method: options.method || 'GET', headers: headers(options), credentials: options.anonymous ? 'omit' : 'include',
        body: options.body && JSON.stringify(options.body), signal: controller.signal,
      })
      if (res.status === 204) return undefined as T
      if (!res.ok) throw checkSession(failure(res.status, await res.json().catch(() => null)), revision)
      return await res.json() as T
    } finally {
      clearTimeout(timer)
    }
  }
  // #endif
  // #ifdef MP-WEIXIN
  return new Promise<T>((resolve, reject) => {
    uni.request({
      url, method: options.method || 'GET', data: options.body, header: headers(options),
      timeout: 15000,
      success: ({ statusCode, data }) => {
        if (statusCode >= 200 && statusCode < 300) resolve(data as T)
        else reject(checkSession(failure(statusCode, data), revision))
      },
      fail: () => reject(failure(0, null)),
    })
  })
  // #endif
}

export async function putImageBytes<T>(path: string, data: ArrayBuffer): Promise<T> {
  const url = endpoint(path)
  const revision = sessionRevision
  const header = { ...headers({}), 'Content-Type': 'application/octet-stream' }
  // #ifdef H5
  {
    const res = await fetch(url, { method: 'PUT', credentials: 'include', headers: header, body: data })
    if (!res.ok) throw checkSession(failure(res.status, await res.json().catch(() => null)), revision)
    return res.json()
  }
  // #endif
  // #ifdef MP-WEIXIN
  return new Promise<T>((resolve, reject) => uni.request({
    url, method: 'PUT', data, header, timeout: 60000,
    success: r => r.statusCode >= 200 && r.statusCode < 300 ? resolve(r.data as T)
      : reject(checkSession(failure(r.statusCode, r.data), revision)),
    fail: () => reject(failure(0, null)),
  }))
  // #endif
}

export async function accountImageData(path: string): Promise<string> {
  const url = endpoint(path)
  // #ifdef H5
  {
    const res = await fetch(url, { credentials: 'include', cache: 'no-store', headers: headers({}) })
    if (!res.ok) throw failure(res.status, null)
    const blob = await res.blob()
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = reject
      reader.readAsDataURL(blob)
    })
  }
  // #endif
  // #ifdef MP-WEIXIN
  return new Promise((resolve, reject) => uni.request({
    url, header: headers({}), responseType: 'arraybuffer',
    success: r => r.statusCode === 200
      ? resolve('data:image/jpeg;base64,' + uni.arrayBufferToBase64(r.data as ArrayBuffer))
      : reject(failure(r.statusCode, null)),
    fail: () => reject(failure(0, null)),
  }))
  // #endif
}

export interface StreamHandle {
  done: Promise<void>
  abort: () => void
}
export function streamPost<T>(path: string, body: object, onEvent: (name: string, data: T) => void): StreamHandle {
  const url = endpoint(path)
  const options: RequestOptions = { method: 'POST', body }
  let gotResult = false
  const consume = sseFrames((event, data) => {
    if (gotResult) return
    onEvent(event, data as T)
    if (event === 'result') gotResult = true
  })
  function expectResult() {
    if (!gotResult) throw new ApiError(0, 'stream_interrupted', '消息连接已中断，稍后可重试。')
  }
  // #ifdef H5
  {
    const controller = new AbortController()
    const done = (async () => {
      const response = await fetch(url, {
        method: 'POST', credentials: 'include', headers: headers(options, true),
        body: JSON.stringify(body), signal: controller.signal,
      })
      if (!response.ok) throw failure(response.status, await response.json().catch(() => null))
      const reader = response.body?.getReader()
      if (!reader) consume(await response.text())
      else {
        const decoder = new TextDecoder()
        try {
          for (;;) {
            const chunk = await reader.read()
            if (chunk.done) break
            consume(decoder.decode(chunk.value, { stream: true }))
          }
          consume(decoder.decode())
        } finally {
          reader.releaseLock()
        }
      }
      expectResult()
    })()
    return { done, abort: () => controller.abort() }
  }
  // #endif
  // #ifdef MP-WEIXIN
  type ChunkedTask = ReturnType<typeof uni.request> & {
    onChunkReceived?: (listener: (chunk: { data: ArrayBuffer }) => void) => void
  }
  let task: ChunkedTask
  let sawChunks = false
  const decoder = utf8Lines(consume)
  const done = new Promise<void>((resolve, reject) => {
    task = uni.request({
      url, method: 'POST', data: body, header: headers(options, true), dataType: 'text', timeout: 110000,
      enableChunked: true,
      success: ({ statusCode, data }) => {
        if (statusCode < 200 || statusCode >= 300) {
          let detail: unknown = data
          if (typeof data === 'string') {
            try { detail = JSON.parse(data) } catch { detail = null }
          }
          reject(failure(statusCode, detail))
          return
        }
        try {
          if (sawChunks) decoder.flush()
          else if (data instanceof ArrayBuffer) { decoder.write(data); decoder.flush() }
          else if (typeof data === 'string') consume(data)
          expectResult()
          resolve()
        } catch (error) {
          reject(error)
        }
      },
      fail: () => reject(failure(0, null)),
    })
    task.onChunkReceived?.(({ data }: { data: ArrayBuffer }) => {
      sawChunks = true
      try {
        decoder.write(data)
      } catch (error) {
        reject(error)
        task.abort()
      }
    })
  })
  return { done, abort: () => task.abort() }
  // #endif
}

function setIdentity(result: SessionResult) {
  // #ifdef MP-WEIXIN
  if (result.access_token) uni.setStorageSync(tokenKey, result.access_token)
  // #endif
  sessionRevision++
  identity.value = result.account
  return result.account
}

function transport(): 'web' | 'bearer' {
  // #ifdef MP-WEIXIN
  return 'bearer'
  // #endif
  return 'web'
}

export function restoreIdentity(refresh = false, strict = false) {
  if (!live) return Promise.resolve()
  if (refresh && !restoring) initialization = undefined
  if (!initialization) {
    const revision = sessionRevision
    restoring = true
    let hasSession = true
    // #ifdef MP-WEIXIN
    hasSession = Boolean(readStorage(tokenKey, ''))
    // #endif
    initialization = (hasSession ? api<Identity>('/auth/session') : Promise.resolve(null))
      .then((user) => {
        if (!user || revision !== sessionRevision) return
        if (identity.value?.id !== user.id) sessionRevision++
        identity.value = user
        // #ifdef MP-WEIXIN
        if (!user.is_guest && !user.wechat_linked) setWechatAutoSignInOff(true)
        // #endif
      })
      .catch((error) => {
        if (error instanceof ApiError && error.status === 401) return
        if (revision === sessionRevision) initialization = undefined
        throw error
      })
      // #ifdef MP-WEIXIN
      .then(restoreWechatIdentity)
      // #endif
      .finally(() => { restoring = false })
  }
  return strict ? initialization : initialization.catch(() => undefined)
}

export async function requireVisitor() {
  await restoreIdentity()
  if (identity.value) return identity.value
  if (!initialization) throw new ApiError(0, 'session_unavailable', '暂时无法确认当前会话，请恢复连接后重试。')
  guestRequest ||= api<SessionResult>('/auth/guest', {
    method: 'POST', body: { transport: transport() },
  }).then(setIdentity).finally(() => { guestRequest = undefined })
  return guestRequest
}

export async function authenticate(
  mode: 'login' | 'register',
  fields: { identifier: string; password: string } | { username: string; password: string; display_name?: string; invite_code?: string },
  carryReading?: string,
  preserveGuest = true,
) {
  await restoreIdentity()
  if (guestRequest) await guestRequest
  if (mode === 'register' && !identity.value) await requireVisitor()
  const result = await api<SessionResult>('/auth/' + mode, {
    method: 'POST', body: {
      ...fields, transport: transport(),
      preserve_guest: mode === 'register' ? preserveGuest : undefined,
      carry_reading_id: mode !== 'register' && identity.value?.is_guest ? carryReading : undefined,
    },
  })
  // #ifdef MP-WEIXIN
  setWechatAutoSignInOff(!result.account.wechat_linked)
  // #endif
  setIdentity(result)
  return result
}

const emailCodePaths = {
  bind_email: '/auth/email/code',
  reset_password: '/auth/send-code',
  email_login: '/auth/email/login/code',
}
export type EmailPurpose = keyof typeof emailCodePaths

export function authStatus() {
  return api<{ email_codes: boolean; wechat_login: boolean }>('/auth/status')
}

export function sendEmailCode(email: string, purpose: EmailPurpose, change = false) {
  return api<{ cooldown: number }>(emailCodePaths[purpose], { method: 'POST', body: { email, replace_existing: change || undefined } })
}

export async function authenticateEmail(email: string, code: string, carryReading?: string) {
  await restoreIdentity()
  if (guestRequest) await guestRequest
  const result = await api<SessionResult>('/auth/email/login', {
    method: 'POST', body: { email, code, carry_reading_id: identity.value?.is_guest ? carryReading : undefined },
  })
  setIdentity(result)
  return result
}

export async function resetPassword(email: string, code: string, password: string) {
  await api('/auth/reset-password', { method: 'POST', body: { email, code, password } })
  // #ifdef MP-WEIXIN
  setWechatAutoSignInOff(true)
  // #endif
  clearIdentity()
}

export function wechatCode(): Promise<string> {
  // #ifdef MP-WEIXIN
  return new Promise((resolve, reject) => {
    const failed = () => reject(new ApiError(0, 'wechat_cancelled', '微信验证未完成，请重试或使用账号密码登录。'))
    uni.login({ provider: 'weixin', success: ({ code }) => code ? resolve(code) : failed(), fail: failed })
  })
  // #endif
  // #ifndef MP-WEIXIN
  return Promise.reject(new Error('请在微信小程序内操作。'))
  // #endif
}

function requestWechatSignIn(code: string, carryReading?: string, preserveGuest = true, inviteCode?: string) {
  return api<SessionResult>('/auth/wechat', {
    method: 'POST', body: { code, carry_reading_id: carryReading, preserve_guest: preserveGuest, invite_code: inviteCode },
  })
}

// #ifdef MP-WEIXIN
export function rememberWechatInvite(value: unknown) {
  if (typeof value === 'string' && /^[a-f0-9]{12}$/i.test(value)) wechatInvite = value
}

function setWechatAutoSignInOff(value: boolean) {
  if (value === wechatAutoSignInOff) return
  wechatAutoSignInOff = value
  try { uni.setStorageSync(wechatAutoSignInKey, value) }
  catch { /* Keep the user's choice for this run if storage is unavailable. */ }
}

async function restoreWechatIdentity() {
  if (wechatAutoSignInOff || guestRequest) return
  const account = identity.value
  const needsUsername = account?.wechat_linked && !account.username && !account.password_set
  if (account && !account.is_guest && !needsUsername) return
  const revision = sessionRevision
  try {
    const code = await wechatCode()
    if (revision !== sessionRevision || wechatAutoSignInOff) return
    const result = await requestWechatSignIn(code, undefined, true, wechatInvite)
    if (revision !== sessionRevision) return
    setIdentity(result)
    wechatInvite = undefined
  } catch {
    // Public pages and password login remain available if WeChat is unavailable.
  }
}
// #endif

export async function authenticateWechat(carryReading?: string, preserveGuest = true, inviteCode?: string) {
  await restoreIdentity()
  if (guestRequest) await guestRequest
  const result = await requestWechatSignIn(await wechatCode(), carryReading, preserveGuest, inviteCode)
  // #ifdef MP-WEIXIN
  setWechatAutoSignInOff(false)
  wechatInvite = undefined
  // #endif
  setIdentity(result)
  return result
}

export async function bindWechat() {
  const revision = sessionRevision
  const code = await wechatCode()
  if (revision !== sessionRevision) throw new ApiError(409, 'account_changed', '账号已切换，请重新开始绑定。')
  const value = await api<Identity>('/auth/wechat/bind', {
    method: 'POST', body: { code },
  })
  if (revision === sessionRevision) {
    identity.value = value
    // #ifdef MP-WEIXIN
    setWechatAutoSignInOff(false)
    // #endif
  }
}

export async function updateCredentials(fields: { username?: string; password?: string; current_password?: string }, withWechat = false) {
  const result = await api<SessionResult>('/auth/credentials', {
    method: 'PUT', body: { ...fields, wechat_code: withWechat ? await wechatCode() : undefined },
  })
  setIdentity(result)
}

export async function bindEmail(email: string, code: string, currentPassword?: string, change = false, withWechat = false) {
  const revision = sessionRevision
  const wechat = withWechat ? await wechatCode() : undefined
  if (revision !== sessionRevision) throw new ApiError(409, 'account_changed', '账号已切换，请重新验证邮箱。')
  const value = await api<Identity>('/auth/email/bind', {
    method: 'POST', body: { email, code, current_password: currentPassword, wechat_code: wechat, replace_existing: change || undefined },
  })
  if (revision === sessionRevision) identity.value = value
}

export async function signOut() {
  await restoreIdentity()
  try {
    await api('/auth/session', { method: 'DELETE' })
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
  }
  // #ifdef MP-WEIXIN
  setWechatAutoSignInOff(true)
  // #endif
  clearIdentity()
}

export function clearIdentity() {
  sessionRevision++
  uni.removeStorageSync(tokenKey)
  identity.value = null
  if (!restoring) initialization = undefined
}

export function accountStore<T>(name: string, initial: T, forStorage?: (value: T) => T): { state: ShallowRef<T>; write: (value: T) => boolean } {
  if (!live) return localStore(name, initial)
  const key = () => 'xuanji:client:live:' + (identity.value?.id || 'device') + ':' + name
  const state = shallowRef(readStorage(key(), initial))
  watch(() => identity.value?.id, () => { state.value = readStorage(key(), initial) }, { flush: 'sync' })
  function write(value: T) {
    try {
      uni.setStorageSync(key(), forStorage ? forStorage(value) : value)
      state.value = value
      return true
    } catch {
      uni.showToast({ title: '本机保存失败，请重试。', icon: 'none' })
      return false
    }
  }
  return { state, write }
}
