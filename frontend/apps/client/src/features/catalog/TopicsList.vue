<script setup lang="ts">
import { computed } from 'vue'
import NavLink from '../../components/NavLink.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { matchingTopics, topicActions } from '../divination/lightDraw'
import { destination } from '../../shared/navigation'

const props = defineProps<{ search?: string; scope?: 'divination' | 'tarot' }>()
const topics = computed(() => matchingTopics(props.search, props.scope))
</script>

<template>
  <view v-if="topics.length" class="stack">
    <SectionHeading title="占卜专题" />
    <view class="stack">
      <NavLink v-for="topic in topics" :key="topic.id" class="panel topic-link stack" :to="destination('explore', 'topic', { id: topic.id })">
        <text class="panel-head">{{ topic.title }}</text>
        <text class="muted small">{{ topic.description }}</text>
        <text class="gold small">看示例 · {{ topicActions[topic.id]?.label }}</text>
      </NavLink>
    </view>
  </view>
</template>

<style scoped>
.topic-link { text-decoration: none; color: var(--text); }
.topic-link:hover, .topic-link:focus-visible { border-color: var(--gold); }
</style>
