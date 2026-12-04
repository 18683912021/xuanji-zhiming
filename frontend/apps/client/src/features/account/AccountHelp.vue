<script setup lang="ts">
import { computed } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'

const props = defineProps<{ topic?: string }>()
const articles: Record<string, { title: string; parts: { title: string; copy: string }[] }> = {
  records: { title: '找回记录', parts: [
    { title: '从个人中心查找', copy: '打开「体验记录」，按类型、日期或已有的出生档案筛选。搜索框可输入问题、名称、结论或记录里的资料来源。收藏、关联日记及报告可打开当时保存的体验。' },
    { title: '游客的记录', copy: '联机体验后，记录属于当前设备使用的游客会话。注册时可以保留该会话的活动；登录已有账号时，按登录提示选择是否带上当前体验。' },
    { title: '设备草稿和账号记录', copy: '未完成的草稿和显示偏好保存在当前设备。联机会员记录归所属账号，重新登录后可以读取。离线体验保存在当前设备。' },
    { title: '从报告核对资料', copy: '先打开报告正文，选择「查看原始体验结果」。记录详情显示生成时保留的输入、规则版本和依据。' },
  ] },
  privacy: { title: '隐私与分享说明', parts: [
    { title: '出生资料与日记', copy: '出生档案、私人日记、原问题和个人笔记由账号管理。日记与体验之间的关联只在登录原账号后可查看。' },
    { title: '社区公开范围', copy: '社区主页有独立的公开设置。你可以在社区编辑页查看昵称、签名等字段的公开选项，并决定是否显示生日。' },
    { title: '预览公开内容', copy: '生成分享前，预览会列出标题与可选摘要。拿到公开链接的人可以读取这些字段，不能凭链接访问原记录、私人笔记或出生档案。' },
    { title: '撤回或申请处理', copy: '打开「分享管理」可撤回链接，撤回后的原链接将失效。可在客服与反馈查看处理进度，隐私请求由账号本人提交。' },
  ] },
}
const article = computed(() => articles[props.topic || ''])
</script>

<template>
  <view class="panel stack help-article">
    <template v-if="article">
      <text class="panel-head">{{ article.title }}</text>
      <view v-for="part in article.parts" :key="part.title" class="stack help-part">
        <text class="gold content-title">{{ part.title }}</text><text>{{ part.copy }}</text>
      </view>
      <NavLink class="link" :to="destination('account', 'support')">需要帮助？联系客服与反馈</NavLink>
    </template>
    <template v-else>
      <text class="panel-head">帮助内容暂不可用</text>
      <text>请从设置选择一篇可读的帮助。</text>
      <NavLink class="btn" :to="destination('account', 'settings')">打开设置与隐私</NavLink>
    </template>
  </view>
</template>

<style scoped>
.help-article { max-width: 740px; margin-inline: auto; line-height: 1.75; }
.help-part { padding: 16px 0; border-top: 1px solid var(--gilt-edge); }
</style>
