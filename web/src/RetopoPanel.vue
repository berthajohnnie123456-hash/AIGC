<script setup lang="ts">
import { computed, ref, onBeforeUnmount, onMounted } from 'vue'
import { z } from 'zod'
import { Scan, X, RotateCcw, Download, LoaderCircle, PenLine, ZoomIn, Sparkles } from 'lucide-vue-next'
const props = defineProps<{ base: string; deep: boolean }>()
const emit = defineEmits<{ model: [{ base: string; model: string }] }>()
const point = z.tuple([z.number().min(0).max(1), z.number().min(0).max(1)])
const polygon = z.array(point).min(3).max(160)
const advice = z.object({
  action: z.enum(['repair', 'rewire']),
  strength: z.enum(['gentle', 'balanced', 'strong']),
  rounds: z.number().int().min(1).max(3),
  reason: z.string().min(1).max(480),
  region: z.number().int().min(0).max(2).default(0),
})
const plan = advice.extend({ polygon, view: z.number().int() })
const view = z.object({
  origin: z.string(),
  camera: z.array(z.number()),
  initial: z.array(z.number()),
  metrics: z.object({ iou: z.number(), ssim: z.number() }).nullable(),
  regions: z.array(z.object({ polygon, reason: z.string() })),
})
const version = z.object({
  number: z.number(),
  accepted: z.boolean(),
  parent: z.number().nullable(),
  plan: plan.nullable(),
  issues: z.array(z.string()),
  views: z.array(view).min(1),
  stats: z.object({ boundary: z.number(), intersections: z.number().nullable() }),
  edit: z
    .object({
      flips: z.number(),
      filled: z.number(),
      selected: z.number(),
      outside_changes: z.number(),
      quality_before: z.number(),
      quality_after: z.number(),
    })
    .nullable(),
})
const schema = z.object({
  head: z.number(),
  revision: z.number(),
  busy: z.boolean(),
  message: z.string(),
  versions: z.array(version),
  dialog: z.array(z.object({ text: z.string(), version: z.number(), plan })),
})
type Point = z.infer<typeof point>
const state = ref<z.infer<typeof schema>>()
const modal = ref<HTMLDialogElement>()
const pending = ref(false),
  error = ref(''),
  photo = ref(0),
  page = ref(0),
  alpha = ref(50),
  mode = ref('overlay'),
  zoom = ref(1),
  drawing = ref(false),
  points = ref<Point[]>([]),
  text = ref(''),
  reason = ref(''),
  action = ref('rewire'),
  strength = ref('balanced'),
  rounds = ref(1),
  pasted = ref('')
const current = computed(() => state.value?.versions[page.value])
const cam = computed(() => current.value?.views[photo.value])
const edit = computed(() => current.value?.edit)
const busy = computed(() => pending.value || state.value?.busy)
const frozen = computed(() => busy.value || page.value !== state.value?.head)
const link = computed(() => props.base + '/' + page.value + '/')
const img = computed(() => link.value + photo.value + '-')
const modes = { overlay: '原图叠加', outline: '轮廓', heat: '误差热图', risk: '网格风险', wire: '布线' }
const tips: Record<string, string> = {
  overlay: '拖动滑块对比原图与模型',
  outline: '青色为参考图，橙色为模型',
  heat: '蓝到红表示色差增大，轮廓不重合处标为最高值',
  risk: '红色表示瘦长三角面或开放边附近',
  wire: '显示可见三角面的边线',
}
const dragCenter = ref('50% 50%')
const center = computed(() => {
  const a = points.value
  if (drawing.value) return dragCenter.value
  if (a.length < 3 || zoom.value === 1) return '50% 50%'
  return [0, 1]
    .map((k) => {
      const c = a.reduce((s, p) => s + p[k], 0) / a.length
      return Math.max(0, Math.min(1, (zoom.value * c - 0.5) / (zoom.value - 1))) * 100 + '%'
    })
    .join(' ')
})
let timer = 0,
  disposed = false
function reset() {
  points.value = []
  drawing.value = false
  zoom.value = 1
  reason.value = ''
  error.value = ''
}
function selectVersion(n: number) {
  reset()
  page.value = n
  const previous = current.value?.plan
  if (previous) {
    photo.value = previous.view
    points.value = previous.polygon.map((p) => [...p])
    reason.value = previous.reason
  }
}
function suggest(p: Point[]) {
  reset()
  points.value = p.map((x) => [...x])
}
function draw(e: PointerEvent) {
  if (frozen.value || e.button !== 0) return
  const el = e.currentTarget as HTMLElement
  el.setPointerCapture(e.pointerId)
  dragCenter.value = center.value
  points.value = []
  reason.value = ''
  error.value = ''
  drawing.value = true
  move(e)
}
function move(e: PointerEvent) {
  if (!drawing.value) return
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const clip = (n: number) => Math.max(0, Math.min(1, n))
  const x = clip((e.clientX - r.left) / r.width),
    y = clip((e.clientY - r.top) / r.height)
  const prev = points.value.at(-1)
  if (prev && Math.hypot(x - prev[0], y - prev[1]) < 0.007) return
  if (points.value.length >= 160) points.value = points.value.filter((_, i) => i % 2 === 0)
  points.value.push([x, y])
}
function finish(e: PointerEvent) {
  if (!drawing.value) return
  move(e)
  drawing.value = false
  if (points.value.length < 2) {
    reset()
    return
  }
  const area =
    Math.abs(
      points.value.reduce((sum, [x, y], i, arr) => {
        const b = arr[(i + 1) % arr.length]
        return sum + x * b[1] - y * b[0]
      }, 0),
    ) / 2
  const [x, y] = points.value[0],
    [x1, y1] = points.value.at(-1)!
  const box = Math.abs((x1 - x) * (y1 - y))
  if (area < box * 0.04 && box >= 0.0001 && box <= 0.47) {
    points.value = [
      [x, y],
      [x1, y],
      [x1, y1],
      [x, y1],
    ]
    return
  }
  if (area < 0.0001 || area > 0.47) {
    reset()
    error.value = '请圈选较小的完整区域，最多占画面 47%'
  }
}
function usePlan(p: z.infer<typeof plan>) {
  photo.value = p.view
  suggest(p.polygon)
  action.value = p.action
  strength.value = p.strength
  rounds.value = p.rounds
  reason.value = p.reason
}
function paste() {
  try {
    const parsed = advice.strict().parse(JSON.parse(pasted.value))
    const poly = points.value.length ? points.value : cam.value?.regions[parsed.region]?.polygon
    if (!poly) throw Error()
    usePlan({ ...parsed, view: photo.value, polygon: poly })
  } catch {
    error.value = '请检查 JSON 格式与选区编号'
  }
}
let previousAnswers = 0
async function send(op = 'get', fields: Record<string, unknown> = {}) {
  if (pending.value) return
  pending.value = true
  error.value = ''
  window.clearTimeout(timer)
  try {
    const body =
      op === 'get' ? undefined : JSON.stringify({ op, revision: state.value?.revision ?? 0, ...fields })
    const response = await fetch(props.base, {
      method: body ? 'POST' : 'GET',
      body,
      headers: body
        ? {
            'Content-Type': 'application/json',
            'X-Forma-Patch': op === 'chat' ? 'confirm-codex' : 'local',
          }
        : {},
      signal: AbortSignal.timeout(20000),
    })
    const doc = await response.json()
    if (!response.ok) throw Error(typeof doc.detail === 'string' ? doc.detail : '操作参数无效')
    const data = schema.parse(doc)
    if (disposed) return
    const changed = state.value?.head !== data.head
    if (!state.value) previousAnswers = data.dialog.length
    state.value = data
    if (changed && data.versions.length) {
      selectVersion(data.head)
      emit('model', { base: props.base, model: props.base + '/' + data.head + '/model.glb' })
    }
    if (data.dialog.length > previousAnswers) {
      const entry = data.dialog.at(-1)!
      if (entry.version === data.head) usePlan(entry.plan)
      previousAnswers = data.dialog.length
    }
    if (data.busy) timer = window.setTimeout(() => send(), 1500)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '操作失败'
  } finally {
    pending.value = false
  }
}
function show() {
  modal.value?.showModal()
  if (!state.value?.versions.length && !busy.value) send('prepare')
}
function chat() {
  if (
    !text.value.trim() ||
    !window.confirm(
      '将当前参考图、渲染、热图、网格风险图、所选区域及最近三轮对话摘要发送至 Codex，使用已登录账户额度。只生成建议，是否继续？',
    )
  )
    return
  send('chat', {
    text: text.value,
    view: photo.value,
    polygon: points.value.length ? points.value : null,
  })
}
function apply() {
  send('apply', {
    plan: {
      view: photo.value,
      polygon: points.value,
      action: action.value,
      strength: strength.value,
      rounds: rounds.value,
      reason: reason.value || '工作台手动选择局部区域',
    },
  })
}
onMounted(async () => {
  await send()
  if (props.deep && !disposed) show()
})
onBeforeUnmount(() => {
  disposed = true
  clearTimeout(timer)
})
</script>
<template>
  <div class="patch-entry card">
    <div>
      <strong>原图对照与局部重拓扑</strong
      ><small>{{
        state?.versions.length
          ? '当前 R' + state.head + ' · ' + state.message
          : error || '对齐原图，圈选局部，在 Blender 中调整布线'
      }}</small>
    </div>
    <button class="outline" @click="show"><Scan />打开对照台</button>
  </div>
  <dialog ref="modal" aria-label="原图对照与局部重拓扑" class="patch">
    <div class="head">
      <h2><Scan />原图对照与局部重拓扑</h2>
      <button aria-label="关闭对照" @click="modal?.close()"><X /></button>
    </div>
    <div class="statusbar" role="status">
      <LoaderCircle v-if="busy" />{{ error || state?.message || '正在加载'
      }}<button @click="send()" :disabled="pending">刷新</button>
    </div>
    <div v-if="current && cam" class="studio">
      <div class="canvas">
        <div class="patch-tools">
          <select v-model="photo" @change="reset" aria-label="参考视图">
            <option v-for="(v, i) in current.views" :value="i" :key="i">
              {{ v.origin === 'generated' ? '推断' : v.origin === 'replacement' ? '替换' : '原图' }} ·
              {{ v.initial.join('° / ') }}°
            </option>
          </select>
          <button v-for="(title, k) in modes" :key="k" :class="{ active: mode === k }" @click="mode = k">
            {{ title }}
          </button>
        </div>
        <div class="frame">
          <div
            class="art"
            :style="{ transform: 'scale(' + zoom + ')', transformOrigin: center }"
            @pointerdown="draw"
            @pointermove="move"
            @pointerup="finish"
            @pointercancel="reset"
          >
            <img :src="img + (mode === 'overlay' ? 'render' : mode) + '.png'" alt="模型对照" />
            <img
              v-if="mode === 'overlay'"
              :src="img + 'ref.png'"
              :style="{ opacity: alpha / 100 }"
              alt="参考图"
            />
            <svg viewBox="0 0 1 1" aria-hidden="true">
              <polygon
                v-if="points.length"
                :points="points.map((p) => p.join(',')).join(' ')"
                stroke="#007c70"
                fill="#16d8af2d"
                stroke-width=".004"
              />
            </svg>
          </div>
        </div>
        <div class="patch-tools">
          <label v-if="mode === 'overlay'"
            >参考图 {{ alpha }}%
            <input v-model.number="alpha" type="range" min="0" max="100" aria-label="参考图不透明度"
          /></label>
          <button v-for="n in [1, 2, 4]" :key="n" :class="{ active: zoom === n }" @click="zoom = n">
            <ZoomIn v-if="n === 1" />{{ n }}×
          </button>
        </div>
        <small>{{ tips[mode] }} · 配准 {{ cam.camera.join('° / ') }}°</small>
        <div class="stats">
          <span v-if="cam.metrics"
            >IoU {{ cam.metrics.iou.toFixed(4) }} · SSIM {{ cam.metrics.ssim.toFixed(4) }}</span
          ><span v-else>无法评估</span
          ><span>{{ cam.origin === 'generated' ? '推断图仅供参考' : '原图复核' }}</span>
        </div>
      </div>
      <div class="controls">
        <h3>版本与回退</h3>
        <div class="patch-tools">
          <select v-model="page" @change="selectVersion(page)" aria-label="局部版本">
            <option v-for="v in state?.versions" :key="v.number" :value="v.number">
              R{{ v.number }}
              {{ v.number === state?.head ? '· 当前' : v.accepted ? '· 可恢复' : '· 已拒绝' }}
              {{ v.parent !== null ? '← R' + v.parent : '· 原件' }}
            </option>
          </select>
          <button
            v-if="page !== state?.head && current.accepted"
            class="outline"
            :disabled="busy"
            @click="send('restore', { target: page })"
          >
            <RotateCcw />设为当前
          </button>
          <a v-if="current.accepted" :href="link + 'model.glb'" download><Download />GLB</a>
          <a v-if="current.accepted && page > 0" :href="link + 'model.blend'" download>.blend</a>
        </div>
        <small v-if="edit"
          >换边 {{ edit.flips }} · 补孔 {{ edit.filled }} · 选区外变动 {{ edit.outside_changes
          }}<br />三角形质量 {{ edit.quality_before.toFixed(4) }} →
          {{ edit.quality_after.toFixed(4) }}</small
        >
        <small
          >开放边 {{ current.stats.boundary }} · 相交三角面 {{ current.stats.intersections ?? '未测' }}
          {{ current.issues.join(' / ') }}</small
        >
        <fieldset :disabled="frozen">
          <h3><PenLine />选区</h3>
          <small>沿轮廓圈选、沿对角线拖出矩形，或选择建议区域。只改选区内可见的完整面。</small>
          <div class="patch-tools">
            <button v-for="(r, i) in cam.regions" :key="i" class="chip" @click="suggest(r.polygon)">
              {{ r.reason }} {{ i + 1 }}</button
            ><button @click="reset">清除</button>
          </div>
          <h3><Sparkles />Codex 对话</h3>
          <textarea
            v-model="text"
            placeholder="例如，改善窗框附近的瘦长面，保留栏杆和硬边"
            maxlength="600"
            aria-label="局部要求"
          ></textarea>
          <div class="patch-tools">
            <button class="outline" @click="chat" :disabled="!text.trim()">获取 Codex 建议</button
            ><small>需确认发送</small>
          </div>
          <details>
            <summary>对话记录与离线回填</summary>
            <div v-for="(d, i) in state?.dialog" :key="i">
              <p>R{{ d.version }} · {{ d.text }}</p>
              <small>{{ d.plan.reason }}</small><button
                v-if="d.version === page"
                @click="usePlan(d.plan)"
              >
                采用此建议
              </button>
            </div>
            <small
              >可在已有 Codex 会话中分析对照图，按下方格式粘贴建议。region 从 0
              开始，优先保留手工选区。</small
            >
            <textarea
              v-model="pasted"
              aria-label="回填 JSON"
              placeholder='{"action":"rewire","strength":"balanced","rounds":1,"reason":"保留轮廓","region":0}'
            ></textarea
            ><button @click="paste">载入方案</button>
          </details>
          <p v-if="reason">{{ reason }}</p>
          <h3>Blender 操作</h3>
          <div class="patch-tools">
            <select v-model="action" aria-label="操作">
              <option value="rewire">局部换边</option>
              <option value="repair">换边并补小孔</option>
            </select>
            <select v-model="strength" aria-label="强度">
              <option value="gentle">保守</option>
              <option value="balanced">均衡</option>
              <option value="strong">加强</option>
            </select>
            <select v-model="rounds" aria-label="轮次">
              <option v-for="i in 3" :key="i" :value="i">最多 {{ i }} 轮</option>
            </select>
          </div>
          <button class="apply" :disabled="points.length < 3" @click="apply">
            执行局部重拓扑并复检
          </button>
          <small>自动保留原件。若几何或对照复检失败，将停止并保留上一有效版本。</small>
        </fieldset>
      </div>
    </div>
    <button class="outline" v-else-if="!busy" @click="send('prepare')">重新准备对照</button>
  </dialog>
</template>
<style scoped>
.patch-entry,
.head,
.patch-tools,
.stats,
.statusbar,
h3,
label {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.patch-entry,
.head,
.stats,
.statusbar {
  justify-content: space-between;
}
.patch-entry {
  padding: 16px 20px;
}
.patch-entry small,
.patch small {
  display: block;
  font-size: 12px;
  line-height: 1.65;
  color: #697481;
  margin: 5px 0;
}
.patch {
  width: min(1160px, 96vw);
  max-height: 94dvh;
  padding: 0 22px 20px;
  overflow: auto;
  color: #202832;
  border: 0;
}
.head {
  position: sticky;
  top: 0;
  background: white;
  z-index: 2;
  padding: 17px 0;
}
.statusbar {
  background: #f0f6f5;
  color: #196255;
  padding: 9px 14px;
  border-radius: 8px;
  font-size: 13px;
  justify-content: start;
}
.statusbar button {
  margin-left: auto;
}
.studio {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(305px, 1fr);
  gap: 24px;
  margin-top: 14px;
}
.frame {
  position: relative;
  overflow: hidden;
  background: #e8eaec;
  aspect-ratio: 1;
  max-width: min(65vh, 100%);
  margin: 10px auto;
  border-radius: 9px;
}
.art,
.art img,
.art svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  touch-action: none;
  cursor: crosshair;
  user-select: none;
}
.art img,
.art svg {
  pointer-events: none;
}
.patch-tools {
  gap: 6px;
  font-size: 13px;
}
.patch-tools button,
.patch-tools a {
  padding: 7px;
  border-radius: 6px;
}
.patch-tools button.active,
.chip {
  background: #e8f5f2;
  color: #10645c;
}
.patch-tools select,
.patch-tools .outline {
  padding: 0 9px;
  height: 34px;
}
fieldset {
  padding: 0;
  border: 0;
  margin: 0;
  min-width: 0;
}
fieldset:disabled {
  opacity: 0.58;
}
h3 {
  font-size: 14px;
  margin: 14px 0 8px;
}
.controls {
  border-left: 1px solid var(--line);
  padding-left: 20px;
  overflow-wrap: anywhere;
}
.controls > h3 {
  margin-top: 0;
}
textarea {
  font: inherit;
  display: block;
  width: 100%;
  border: 1px solid #d9dfe3;
  border-radius: 7px;
  padding: 10px;
  min-height: 64px;
  resize: vertical;
  margin: 8px 0;
}
.apply {
  background: #1e3639;
  color: white;
  padding: 12px;
  width: 100%;
  border-radius: 8px;
  margin: 12px 0 5px;
}
summary {
  cursor: pointer;
  font-size: 13px;
  color: #547075;
  margin: 10px 0;
}
.stats {
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
@media (max-width: 850px) {
  .studio {
    grid-template-columns: 1fr;
  }
  .controls {
    border: 0;
    padding: 0;
  }
  .patch {
    padding: 0 12px 15px;
  }
  .head h2 {
    font-size: 16px;
  }
}
</style>
