<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Run } from './api'
const props = defineProps<{ run: Run; detailed?: boolean }>()
const result = computed(() => props.run.repair)
const angle = ref(0)
const fields = [
  ['boundary', '开放边'],
  ['nonmanifold', '非流形边'],
  ['intersections', '自相交面'],
  ['degenerate', '退化面'],
  ['duplicate', '重复面'],
  ['components', '连通块'],
  ['detached', '疑似悬空块'],
  ['faces', '三角面'],
] as const
const names = { auto: '自动识别', building: '建筑', sculpture: '雕塑', general: '通用' }
const actions = { inspect: '检测', local: '局部修补', volume: '薄壳重建' }
const pct = (v: number | null) => (v === null ? '未测' : (v * 100).toFixed(2) + '%')
</script>
<template>
  <div v-if="result" class="repair-result">
    <p>{{ run.reason }}</p>
    <small
      >{{ names[result.category] }} · {{ actions[result.action]
      }}<template v-if="run.parent_id">
        · 来源 {{ run.parent_id.slice(0, 8) }} / V{{ run.parent_iteration }}</template
      ></small
    >
    <template v-if="result.before">
      <div class="photos" :class="{ single: !result.after }">
        <figure v-for="side in result.after ? ['before', 'after'] : ['before']" :key="side">
          <img
            :src="'/api/runs/' + run.id + '/inspection/' + side + '/' + angle"
            :alt="side === 'before' ? '原版白模' : '候选白模'"
          />
          <figcaption>
            {{ side === 'before' ? '原版' : result.state === 'accepted' ? '修复版' : '未采用候选' }}
          </figcaption>
        </figure>
      </div>
      <label
        >同步视角
        <input v-model.number="angle" aria-label="同步视角" type="range" min="0" max="7" step="1" />
        {{ angle * 45 }}°</label
      >
      <table>
        <thead>
          <tr>
            <th>几何复检</th>
            <th>原版</th>
            <th v-if="result.after">{{ result.state === 'accepted' ? '修复版' : '候选' }}</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>八向薄层占比</td>
            <td>{{ pct(result.before.thin) }}</td>
            <td v-if="result.after">{{ pct(result.after.thin) }}</td>
          </tr>
          <tr v-for="[key, title] in detailed ? fields : fields.slice(0, 3)" :key="key">
            <td>{{ title }}</td>
            <td>{{ result.before[key] ?? '未测' }}</td>
            <td v-if="result.after">{{ result.after[key] ?? '未测' }}</td>
          </tr>
          <tr>
            <td>闭合体</td>
            <td>{{ result.before.closed ? '是' : '否' }}</td>
            <td v-if="result.after">{{ result.after.closed ? '是' : '否' }}</td>
          </tr>
          <tr v-if="detailed">
            <td>支撑投影</td>
            <td>{{ result.before.supported ? '在范围内' : '待复核' }}</td>
            <td v-if="result.after">{{ result.after.supported ? '在范围内' : '待复核' }}</td>
          </tr>
        </tbody>
      </table>
      <small v-if="result.overlaps.length"
        >八向最低轮廓 IoU {{ Math.min(...result.overlaps).toFixed(3) }} · 与原版对比</small
      >
      <p v-if="result.before.flags.length">检测提示 · {{ result.before.flags.join('，') }}</p>
      <p v-if="result.fragments">候选移除微小悬空碎片 {{ result.fragments }} 个</p>
      <p v-if="result.after?.flags.length">候选提示 · {{ result.after.flags.join('，') }}</p>
      <small v-if="detailed"
        >薄层按射线首次穿过的距离估计。设计开口、粘连与悬空部件需人工核对。几何通过不代表纹理和结构已验收。</small
      >
    </template>
  </div>
</template>
<style scoped>
.repair-result {
  font-size: 13px;
  line-height: 1.6;
  margin-top: 12px;
}
.photos {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin: 14px 0;
}
.photos.single {
  grid-template-columns: minmax(0, 320px);
}
figure {
  position: relative;
  margin: 0;
}
figure img {
  display: block;
  width: 100%;
  border-radius: 10px;
  background: #e9edef;
  aspect-ratio: 1;
}
figcaption {
  position: absolute;
  top: 6px;
  left: 6px;
  background: #fffd;
  padding: 2px 9px;
  border-radius: 6px;
  font-size: 12px;
}
label {
  display: flex;
  align-items: center;
  gap: 10px;
}
input {
  flex: 1;
  min-width: 0;
  accent-color: #b85132;
}
table {
  margin: 12px 0;
  width: 100%;
  border-collapse: collapse;
  text-align: right;
  font-variant-numeric: tabular-nums;
}
th,
td {
  padding: 6px 0;
  border-bottom: 1px solid #edf0f2;
}
th:first-child,
td:first-child {
  text-align: left;
}
</style>
