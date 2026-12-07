<script setup lang="ts">
import { dismissDropdown } from './shared/dropdown'
import { onHide, onLaunch, onShow } from '@dcloudio/uni-app'
import { deferAccountRefresh } from './features/account/authFlow'
import { avatarVisibilityRevision } from './features/account/portraits'
import { restoreIdentity } from './shared/api'
// #ifdef MP-WEIXIN
import { rememberWechatInvite } from './shared/api'
// #endif
import { refreshReadings } from './features/divination/records'
import { refreshPersonal } from './features/account/state'
import { refreshFavorites } from './features/account/favorites'
import { refreshZodiac } from './features/catalog/remote'
import { refreshReports } from './features/ai/reports'
import { refreshConversations } from './features/ai/remote'
import { refreshCalendarEvents } from './features/calendar/events'
import { checkEventReminders } from './features/calendar/eventReminders'
import { pauseTodayClock, resumeTodayClock } from './features/calendar/todayClock'

let reminders: ReturnType<typeof setInterval> | undefined
let foreground = false
onShow(() => {
  // #ifdef MP-WEIXIN
  rememberWechatInvite(uni.getEnterOptionsSync?.().query?.invite)
  // #endif
  avatarVisibilityRevision.value++
  resumeTodayClock()
  foreground = true
  clearInterval(reminders)
  reminders = setInterval(checkEventReminders, 60000)
  void restoreIdentity(true).then(() => { if (foreground) checkEventReminders() })
})
onHide(() => {
  dismissDropdown()
  pauseTodayClock()
  foreground = false
  clearInterval(reminders)
})

onLaunch(async (launch) => {
  // #ifdef MP-WEIXIN
  rememberWechatInvite(launch?.query?.invite)
  // #endif
  let entry = launch?.path || ''
  // #ifdef H5
  entry = window.location.pathname
  // #endif
  void refreshZodiac().catch(() => undefined)
  if (['ai', 'pages/ai/index'].includes(entry.replace(/^\//, ''))) {
    deferAccountRefresh()
    void restoreIdentity().then(() => refreshCalendarEvents()).catch(() => undefined)
    return
  }
  await restoreIdentity()
  await Promise.allSettled([refreshReadings(), refreshPersonal()])
  void Promise.allSettled([refreshConversations(), refreshReports(), refreshFavorites()])
  void refreshCalendarEvents().catch(() => undefined).then(() => { if (foreground) checkEventReminders() })
})
</script>

<style>
@import '@xuanji/theme/tokens.css';
@import './styles/base.css';
</style>
