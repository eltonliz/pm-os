<template>
  <span v-if="enabled" class="uc-badge-wrap" :data-uc="ucId" data-uc-badge="visible">
    <button
      type="button"
      class="uc-badge-trigger"
      :title="`${ucId}: ${title}`"
      @click.stop="open = !open"
    >
      ?
    </button>
    <div v-if="open" class="uc-badge-popover" @click.stop>
      <div class="uc-badge-header">
        <span class="uc-badge-id">{{ ucId }}</span>
        <button type="button" class="uc-badge-close" @click="open = false">✕</button>
      </div>
      <div class="uc-badge-title">{{ title }}</div>
      <p class="uc-badge-summary">{{ summary }}</p>
      <div v-if="preconditions.length > 0" class="uc-badge-section">
        <div class="uc-badge-label">前置条件</div>
        <ul>
          <li v-for="(item, idx) in preconditions" :key="idx">{{ item }}</li>
        </ul>
      </div>
      <div v-if="rules.length > 0" class="uc-badge-section">
        <div class="uc-badge-label">关键业务规则</div>
        <ul>
          <li v-for="(r, idx) in rules" :key="idx">{{ r }}</li>
        </ul>
      </div>
    </div>
  </span>
  <span v-else :data-uc="ucId" data-uc-badge="hidden" hidden />
</template>

<script setup lang="ts">
import { computed, inject, ref, type Ref } from 'vue'

/**
 * 页面元素旁的 [?] PRD 用例验收卡（Vue 3 版，与 React UseCaseBadge.tsx 对齐）
 * 在根组件中通过 provide('pmOsUcInspection', ref(false)) 控制全局开关；
 * 支持 URL 参数 ?pm_qa=1 自动开启，关闭状态下保留隐藏 data-uc 锚点供 E2E 定位。
 */
withDefaults(
  defineProps<{
    ucId: string
    title: string
    summary: string
    rules?: string[]
    preconditions?: string[]
  }>(),
  {
    rules: () => [],
    preconditions: () => [],
  }
)

const qaFromUrl =
  typeof window !== 'undefined' &&
  new URLSearchParams(window.location.search).get('pm_qa') === '1'
const injected = inject<Ref<boolean> | null>('pmOsUcInspection', null)
const enabled = computed(() => (injected ? injected.value : false) || qaFromUrl)
const open = ref(false)
</script>

<style scoped>
.uc-badge-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  margin-left: 6px;
}
.uc-badge-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 999px;
  border: none;
  background: #2563eb;
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}
.uc-badge-trigger:hover {
  background: #1d4ed8;
}
.uc-badge-popover {
  position: absolute;
  left: 0;
  top: 28px;
  z-index: 50;
  width: 320px;
  padding: 14px;
  border-radius: 12px;
  border: 1px solid #e2e8f0;
  background: #fff;
  color: #334155;
  font-size: 12px;
  text-align: left;
  box-shadow: 0 10px 25px rgba(15, 23, 42, 0.14);
}
.uc-badge-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.uc-badge-id {
  padding: 2px 8px;
  border-radius: 6px;
  background: #eff6ff;
  color: #1d4ed8;
  font-family: ui-monospace, monospace;
  font-weight: 600;
}
.uc-badge-close {
  border: none;
  background: transparent;
  color: #94a3b8;
  cursor: pointer;
}
.uc-badge-title {
  margin-bottom: 6px;
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}
.uc-badge-summary {
  margin: 0 0 8px;
  line-height: 1.5;
  color: #475569;
}
.uc-badge-section {
  margin-top: 8px;
}
.uc-badge-label {
  font-weight: 600;
  color: #1e293b;
  margin-bottom: 4px;
}
.uc-badge-section ul {
  margin: 0;
  padding-left: 16px;
}
</style>
