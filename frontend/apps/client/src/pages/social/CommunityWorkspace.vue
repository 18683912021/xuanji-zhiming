<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import { apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { signById } from '../../features/catalog/zodiac'
import CommunityAvatar from '../../features/social/CommunityAvatar.vue'
import PublicProfileEditor from './PublicProfileEditor.vue'
import {
  changeCommunityRelation, communityPageSize, communityPermissions, getCommunityPerson, getCommunityPost,
  listCommunityPosts, listCommunityRelations, listCommunityReports, listCommunityReview, ownCommunity, postLabels,
  reactCommunityPost, reasonLabels, reviewCommunityReport, reviewLabels, saveCommunityPost, sendCommunityReport,
  withdrawCommunityPost, type CommunityPost, type OwnProfile, type ProfileCard, type PublicProfile, type ReportReceipt, type ReviewRow,
} from '../../features/social/community'

const props = defineProps<{ view: string; query: Query }>()
const member = computed(() => Boolean(identity.value && !identity.value.is_guest))
const administrator = ref(false)
const own = computed(() => props.view === 'person' && (!props.query.id || props.query.id === 'self' || identity.value?.id === props.query.id))
const profile = ref<OwnProfile>()
const person = ref<PublicProfile>()
const entries = ref<CommunityPost[]>([])
const single = ref<CommunityPost>()
const people = ref<ProfileCard[]>([])
const receipts = ref<ReportReceipt[]>([])
const queue = ref<ReviewRow[]>([])
const scope = ref<'all' | 'following' | 'mine'>('all')
const relation = ref<'following' | 'followers'>(props.query.tab === 'followers' ? 'followers' : 'following')
const filter = ref('')
const loaded = ref(false)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const more = ref(false)
const body = ref('')
const report = ref<{ kind:'profile' | 'post'; id:string }>()
const reason = ref('')
const detail = ref('')
const created = requestId()
let initializedEdit = false
let generation = 0
const login = computed(() => destination('login', undefined, { next: 'social', nextView: props.view, id:props.query.id, post:props.query.post }))
const documentId = computed(() => props.query.id || 'self')

const isProfilePublic = computed(() => profile.value?.enabled && !profile.value.suspended)
function name(profile?: ProfileCard) { return profile?.nickname || '观星人' }

async function refresh(append = false) {
  if (!live) { loaded.value = true; return }
  if (append && loading.value) return
  const stamp = ++generation
  loading.value = true
  error.value = ''
  try {
    await restoreIdentity()
    const viewer = identity.value?.id
    const current = () => stamp === generation && viewer === identity.value?.id
    if (['profile-edit','publish'].includes(props.view) || own.value) {
      profile.value = member.value ? await ownCommunity() : undefined
      if (!current() || !member.value) return
    }
    if (props.view === 'person') {
      if (own.value && !isProfilePublic.value) { person.value = undefined; return }
      const id = own.value ? identity.value?.id : documentId.value
      if (!id) return
      const info = await getCommunityPerson(id)
      if (!current()) return
      person.value = info
      const result = await listCommunityPosts('all', id, append ? entries.value.length : 0)
      if (current()) savePage(entries, result, append)
    } else if (props.view === 'feed') {
      if (scope.value !== 'all' && !member.value) return
      const values = await listCommunityPosts(scope.value, '', append ? entries.value.length : 0)
      if (current()) savePage(entries, values, append)
    } else if (props.view === 'post' || (props.view === 'publish' && props.query.post)) {
      const id = props.view === 'post' ? props.query.id : props.query.post
      if (!id) return
      const result = await getCommunityPost(id)
      if (!current()) return
      if (props.view === 'publish' && !result.owner) {
        error.value = '只有发布者可以编辑这条动态。'
        return
      }
      single.value = result
      if (props.view === 'publish' && !initializedEdit) {
        body.value = single.value.body
        initializedEdit = true
      }
    } else if (member.value && (props.view === 'following' || props.view === 'blocks')) {
      const values = await listCommunityRelations(props.view === 'blocks' ? 'blocks' : relation.value, append ? people.value.length : 0)
      if (current()) savePage(people, values, append)
    } else if (member.value && props.view === 'reports') {
      const values = await listCommunityReports(append ? receipts.value.length : 0)
      if (current()) savePage(receipts, values, append)
    } else if (member.value && props.view === 'moderation') {
      const permission = await communityPermissions()
      if (!current()) return
      administrator.value = permission.can_review
      if (!administrator.value) return
      const values = await listCommunityReview(filter.value, append ? queue.value.length : 0)
      if (current()) savePage(queue, values, append)
    }
  } catch (cause) {
    if (stamp !== generation) return
    error.value = apiMessage(cause)
    entries.value = []
    person.value = undefined
    single.value = undefined
    more.value = false
  } finally {
    if (stamp === generation) { loading.value = false; loaded.value = true }
  }
}
function savePage<T extends { id: string }>(list: { value: T[] }, values: T[], append: boolean) {
  const items = append ? [...list.value, ...values] : values
  list.value = [...new Map(items.map(item => [item.id,item])).values()]
  more.value = values.length === communityPageSize
}
function selectScope(value: typeof scope.value) {
  if (value === scope.value) return
  scope.value = value
  entries.value = []
  void refresh()
}
function chooseRelation(value: typeof relation.value) {
  relation.value = value
  people.value = []
  void refresh()
}

async function run(task: () => Promise<unknown>, message?: string, reload = true) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await task()
    if (message) toast(message)
    if (reload) await refresh()
  } catch (cause) { error.value = apiMessage(cause); toast(error.value) }
  finally { busy.value = false }
}

function changeFollow(person: PublicProfile) {
  if (!member.value) { go(login.value); return }
  void run(() => changeCommunityRelation(person.id, 'follow', !person.following),
    person.following ? '已取消关注。' : '已关注。')
}
function block(card: ProfileCard) {
  confirmAction('拉黑此用户？', '双方将互相看不到主页与动态，已有关注会解除。', () => run(async () => {
    await changeCommunityRelation(card.id, 'block', true)
    go(destination('social', 'blocks'), 'replace')
  }, '已拉黑。', false))
}
function savePost() {
  const content = body.value.trim()
  const existing = props.query.post
  if (!content || (existing && !single.value?.owner)) return
  const save = () => run(async () => {
    await saveCommunityPost(existing || created, content, Boolean(existing))
    go(destination('social', 'feed'), 'replace')
  }, existing ? '修改已发布。' : '动态已发布。', false)
  if (existing) void save()
  else confirmAction('发布这条动态？', '开放主页期间，访客可以阅读这条文字。', save)
}
function withdraw(post: CommunityPost) {
  confirmAction('撤回这条动态？', '公开页面和原来的访问地址将停止展示，自己的动态列表会保留撤回状态。', () =>
    run(() => withdrawCommunityPost(post.id), '动态已撤回。'))
}
function flag(kind: 'profile' | 'post', id: string) {
  if (!member.value) { go(login.value); return }
  reason.value = ''
  detail.value = ''
  report.value = { kind, id }
}
function submitFlag() {
  const target = report.value
  if (!target || !reason.value) return
  void run(async () => {
    await sendCommunityReport(target.kind, target.id, reason.value, detail.value)
    report.value = undefined
    go(destination('social', 'reports'))
  }, '举报已收到。', false)
}
function review(id: string, action: 'review' | 'hide' | 'dismiss') {
  const submit = () => run(() => reviewCommunityReport(id, action), '审核状态已更新。')
  if (action === 'hide') confirmAction('隐藏被举报内容？', '相关访客入口将停止展示它。处理结果会更新到举报人记录。', submit)
  else void submit()
}

onMounted(() => void refresh())
defineExpose({ refresh })
</script>

<template>
  <view class="stack community-workspace">
    <text v-if="!live" class="panel muted">连接账号服务后可使用社区。</text>
    <template v-else>
      <text v-if="error" class="notice community-error" role="alert">{{ error }}</text>
      <text v-if="!loaded" class="muted" role="status">正在读取社区资料…</text>
      <template v-else-if="!member && (own || ['profile-edit','publish','following','blocks','reports','moderation'].includes(view))">
        <view class="panel stack community-panel">
          <text>登录后可以管理公开主页与社区互动。</text>
          <NavLink class="btn primary" :to="login">去登录</NavLink>
        </view>
      </template>

      <PublicProfileEditor v-else-if="view === 'profile-edit' && profile" :key="profile.account_id" :original="profile"
        :return-to="query.from === 'birthday' || query.from === 'matching'
          ? destination('social', query.from, { matchTab: query.matchTab === 'saved' ? 'saved' : undefined }) : undefined" />

      <template v-else-if="view === 'feed' || view === 'person' || view === 'post'">
        <view v-if="view === 'feed'" class="section-heading">
          <view class="chips">
            <button class="chip" :class="{selected:scope === 'all'}" @tap="selectScope('all')">全部动态</button>
            <button v-if="member" class="chip" :class="{selected:scope === 'following'}" @tap="selectScope('following')">我的关注</button>
            <button v-if="member" class="chip" :class="{selected:scope === 'mine'}" @tap="selectScope('mine')">我的动态</button>
          </view>
          <NavLink class="btn primary" :to="destination('social', 'publish')">发布动态</NavLink>
        </view>
        <view v-if="view === 'person' && own && !person && !isProfilePublic" class="panel stack community-panel">
          <text class="panel-head">我的主页未公开</text>
          <text>{{ profile?.suspended ? '主页当前由社区审核隐藏。' : '先设置愿意公开的内容，再开启主页。' }}</text>
          <view class="actions">
            <NavLink class="btn primary" :to="destination('social', 'profile-edit')">编辑公开资料</NavLink>
            <NavLink class="btn" :to="destination('social', 'reports')">我的举报</NavLink>
          </view>
        </view>
        <view v-else class="community-grid" :class="{ 'community-single': view !== 'person' }">
          <view v-if="person && view === 'person'" class="panel stack community-cover">
            <image :src="silkTexture" class="community-paper" mode="aspectFill" aria-hidden="true" />
            <CommunityAvatar :avatar="person.avatar" large />
            <text class="section-title">{{ name(person) }}</text>
            <text v-if="person.bio">{{ person.bio }}</text>
            <view class="chips community-tags">
              <text v-if="person.sign" class="gold">{{ signById(person.sign).name }}</text>
              <text v-if="person.birthday" class="gold">生日 {{ person.birthday }}</text>
              <text v-if="person.personality" class="gold">{{ person.personality }}</text>
            </view>
            <view class="actions">
              <template v-if="person.owner">
                <NavLink class="btn" :to="destination('social', 'following')">关注 {{ person.following_count }}</NavLink>
                <NavLink class="btn" :to="destination('social', 'following', { tab:'followers' })">粉丝 {{ person.followers_count }}</NavLink>
              </template>
              <text v-else class="small muted">关注 {{ person.following_count }} · 粉丝 {{ person.followers_count }}</text>
            </view>
            <template v-if="person.owner">
              <NavLink class="btn" :to="destination('social', 'profile-edit')">编辑公开资料</NavLink>
              <NavLink class="link" :to="destination('social', 'reports')">我的举报</NavLink>
            </template>
            <template v-else>
              <NavLink class="btn" :to="destination('social', 'chat', { peer: person.id })">真人私聊</NavLink>
              <NavLink class="btn" :to="destination('social', 'invite', { recipient: person.id })">邀请合盘</NavLink>
              <button class="btn primary" :disabled="busy" @tap="changeFollow(person)">{{ person.following ? '取消关注' : '关注' }}</button>
              <view class="actions">
                <button class="link" @tap="flag('profile', person.id)">举报主页</button>
                <button v-if="member" class="link" @tap="block(person)">拉黑</button>
              </view>
            </template>
          </view>
          <view class="stack community-entries">
            <view v-if="view === 'person' && person" class="section-heading">
              <text class="section-title">主页动态</text>
              <NavLink v-if="person.owner" class="link" :to="destination('social', 'publish')">发布动态</NavLink>
            </view>
            <view v-for="post in (view === 'post' ? (single ? [single] : []) : entries)" :key="post.id" class="panel stack community-panel community-post">
              <NavLink class="community-byline" :to="destination('social', 'person', { id:post.owner ? 'self' : post.author.id })">
                <CommunityAvatar :avatar="post.author.avatar" />
                <view><text class="panel-head block">{{ name(post.author) }}</text>
                  <text class="muted small">{{ displayDate(post.created_at) }}<text v-if="post.owner"> · {{ postLabels[post.status] }}</text></text></view>
              </NavLink>
              <text class="community-body" selectable>{{ post.body }}</text>
              <view class="actions">
                <button v-if="post.status === 'published'" class="btn" :disabled="busy"
                  @tap="member ? run(() => reactCommunityPost(post.id, !post.liked)) : go(login)"
                >{{ post.liked ? '已赞' : '点赞' }} {{ post.likes }}</button>
                <template v-if="post.owner && post.status === 'published'">
                  <NavLink class="btn" :to="destination('social', 'publish', { post:post.id })">编辑动态</NavLink>
                  <button class="link" :disabled="busy" @tap="withdraw(post)">撤回动态</button>
                </template>
                <button v-else-if="!post.owner" class="link" @tap="flag('post', post.id)">举报动态</button>
                <NavLink v-if="view !== 'post'" class="link" :to="destination('social','post',{ id:post.id })">查看动态</NavLink>
              </view>
            </view>
            <text v-if="!loading && !entries.length && view !== 'post' && !error" class="panel muted community-panel">
              {{ scope === 'following' ? '关注的人还没有发布动态。' : '这里还没有动态。' }}
            </text>
            <button v-if="more && view !== 'post'" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
          </view>
        </view>
      </template>

      <template v-else-if="view === 'publish'">
        <view v-if="!isProfilePublic && !query.post" class="panel stack community-panel">
          <text>先开放主页，再发布动态。</text>
          <NavLink class="btn" :to="destination('social', 'profile-edit')">设置公开主页</NavLink>
        </view>
        <view v-else-if="!query.post || (single?.owner && single.status === 'published')" class="panel stack community-panel publish-form">
          <text class="field-label">动态正文</text>
          <textarea v-model="body" class="field area community-compose" maxlength="700" placeholder="写一段想公开分享的内容" />
          <text class="muted small">{{ body.trim().length }} / 700</text>
          <button class="btn primary" :disabled="busy || !body.trim()" @tap="savePost">{{ query.post ? '保存修改' : '确认发布' }}</button>
        </view>
      </template>

      <template v-else-if="view === 'following' || view === 'blocks'">
        <view v-if="view === 'following'" class="chips">
          <button class="chip" :class="{selected:relation === 'following'}" @tap="chooseRelation('following')">我关注的人</button>
          <button class="chip" :class="{selected:relation === 'followers'}" @tap="chooseRelation('followers')">关注我的人</button>
        </view>
        <view class="panel stack community-panel">
          <view class="row" v-for="card in people" :key="card.id">
            <view v-if="view === 'blocks'" class="community-byline"><CommunityAvatar :avatar="card.avatar" /><text>{{ name(card) }}</text></view>
            <NavLink v-else class="community-byline" :to="destination('social', 'person', { id:card.id })">
              <CommunityAvatar :avatar="card.avatar" /><text>{{ name(card) }}</text>
            </NavLink>
            <button v-if="view === 'blocks'" class="link" :disabled="busy" @tap="run(() => changeCommunityRelation(card.id,'block',false),'已取消拉黑。')">取消拉黑</button>
          </view>
          <text v-if="!people.length && !loading" class="muted">{{ view === 'blocks' ? '还没有拉黑用户。' : '这个列表暂无用户。' }}</text>
        </view>
        <button v-if="more" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
      </template>

      <template v-else-if="view === 'reports'">
        <view class="section-heading"><text class="section-title">举报进度</text>
          <NavLink class="link" :to="destination('account', 'support')">客服与反馈</NavLink></view>
        <view class="panel stack community-panel">
          <view v-for="entry in receipts" :key="entry.id" class="row">
            <view><text class="block">{{ entry.target_kind === 'post' ? '动态举报' : '主页举报' }} · {{ entry.reason }}</text>
              <text class="muted small">{{ displayDate(entry.created_at) }}</text></view>
            <text class="gold">{{ reviewLabels[entry.status] }}</text>
          </view>
          <text v-if="!receipts.length && !loading" class="muted">你还没有提交过举报。</text>
        </view>
        <button v-if="more" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
      </template>

      <template v-else-if="view === 'moderation'">
        <text v-if="!administrator" class="notice">当前账号无审核权限。</text>
        <template v-else>
          <view class="chips"><button v-for="item in [{ id:'', name:'全部' }, ...Object.entries(reviewLabels).map(([id,name]) => ({ id,name }))]"
            :key="item.id" class="chip" :class="{selected:filter === item.id}" @tap="filter = item.id; queue = []; refresh()">{{ item.name }}</button></view>
          <view v-for="entry in queue" :key="entry.id" class="panel stack community-panel">
            <text class="panel-head">{{ entry.reason }} · {{ reviewLabels[entry.status] }}</text>
            <text class="community-body">{{ entry.evidence.body || entry.evidence.nickname || entry.evidence.bio || '用户公开主页' }}</text>
            <text v-if="entry.details" class="small muted">{{ entry.details }}</text>
            <view v-if="entry.status === 'received' || entry.status === 'reviewing'" class="actions">
              <button v-if="entry.status === 'received'" class="btn" :disabled="busy" @tap="review(entry.id,'review')">开始审核</button>
              <button class="btn primary" :disabled="busy" @tap="review(entry.id,'hide')">隐藏内容</button>
              <button class="btn" :disabled="busy" @tap="review(entry.id,'dismiss')">结案</button>
            </view>
          </view>
          <text v-if="!queue.length && !loading" class="panel muted">当前没有符合条件的举报。</text>
          <button v-if="more" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
        </template>
      </template>
    </template>

    <DetailDialog v-if="report" title="提交社区举报" category="社区与安全" return-label="返回浏览" @close="report = undefined">
      <view class="stack">
        <text class="field-label">举报原因</text>
        <view class="chips"><button v-for="item in reasonLabels" :key="item" class="chip" :class="{selected: reason === item}" @tap="reason = item">{{ item }}</button></view>
        <textarea v-model="detail" class="field area" maxlength="320" :adjust-position="false" placeholder="补充情况（选填）" />
        <button class="btn primary" :disabled="!reason || busy" @tap="submitFlag">提交举报</button>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.community-grid { display:grid; gap:18px; align-items:start; }
.community-panel,.community-cover { border-color:#9a7c605c; background:linear-gradient(145deg,#2e203bdd,#181121e8); box-shadow:inset 0 1px #d6b66c29,0 10px 25px #0c071265; }
.community-cover { position:relative; isolation:isolate; overflow:hidden; background:radial-gradient(ellipse at 20% 12%,#5d436baf,transparent 80%),#1c1226e9; }
.community-paper { position:absolute; inset:0; width:100%; height:100%; opacity:.24; z-index:-1; pointer-events:none; }
.community-byline { display:flex; gap:12px; align-items:center; color:inherit; }
.community-body { white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.75; }
.community-tags { gap:8px 14px; }
.community-compose { min-height:220px; }
.community-workspace .actions,.community-workspace .chips { flex-wrap:wrap; }
.publish-form { max-width:760px; width:100%; }
.community-error { overflow-wrap:anywhere; }
/* #ifdef H5 */
@media (min-width: 768px) {
  .community-grid { grid-template-columns:minmax(245px,.72fr) minmax(0,1.7fr); }
  .community-grid.community-single { grid-template-columns:minmax(0,1fr); max-width:860px; }
  .community-cover { position:sticky; top:calc(var(--shell-header-height) + 16px); }
  .community-entries { grid-column:-2/-1; }
}
 /* #endif */
</style>
