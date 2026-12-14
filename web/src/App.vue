<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
import {
  History,
  Layers,
  Image as Photo,
  Upload,
  RotateCcw,
  Download,
  Box,
  Sparkles,
  Check,
  ChartNoAxesColumn,
  ChevronRight,
  Workflow,
  RefreshCw,
  X,
  Info,
  LoaderCircle,
} from 'lucide-vue-next'
import { request, health, run, type Run, type Provider } from './api'
import ModelView from './ModelView.vue'
const demo = ref<Run>(),
  current = ref<Run>(),
  recent = ref<Run[]>([]),
  index = ref(0)
const error = ref(''),
  busy = ref(false),
  online = ref(false),
  max = ref(10)
const panel = ref<'history' | 'report'>('history'),
  dialog = ref<HTMLDialogElement>(),
  picker = ref<HTMLInputElement>()
const file = ref<File>(),
  preview = ref('')
const mode = ref<Provider>('trellis'),
  localReady = ref(false),
  cloudReady = ref(false),
  gatewayReady = ref(false),
  region = ref('')
const names = { trellis: 'TRELLIS 本地', tripo: 'Tripo 官方', gateway: 'Tripo 网关', mock: '模拟示例' }
const notices = computed(
  () =>
    ({
      trellis: localReady.value
        ? '图片仅在本机处理，使用 RTX 4060 生成带顶点色的网格。'
        : 'TRELLIS 未连接。启动 start-trellis.cmd 后刷新状态。',
      tripo: cloudReady.value
        ? '将上传到 Tripo ' + region.value + '，按账户费率计费。每次提交前都会确认。'
        : '请在服务端 .env 填写 FORMA_TRIPO_API_KEY 并重启。',
      mock: '使用固定相机模型与模拟评分，不调用推理服务。',
      gateway: gatewayReady.value
        ? 'V9-4 网关 · v3.1 · 50 万面上限 · 2K 纹理。图片与令牌将通过明文 HTTP 发送。'
        : '未找到有效的服务端网关令牌文件。',
    })[mode.value],
)
let timer: number | undefined
const progress = ref('')
const round = computed(() => current.value?.rounds[index.value])
const url = computed(() => '/api/runs/' + current.value?.id + '/' + round.value?.model_path)
const metrics = [
  ['iou', '轮廓 IoU'],
  ['ssim', '结构相似度 SSIM'],
  ['lpips', '感知距离 LPIPS'],
] as const
const stages = ['读图分析', '三维建模', '渲染对照', '模型修订']
const states = {
  running: '生成中',
  generated: '已生成',
  passed: '模拟达标',
  limit: '达到上限',
  stalled: '转人工',
  manual: '人工放行',
  failed: '任务失败',
}
const status = computed(() =>
  !current.value
    ? ''
    : round.value && index.value < current.value.rounds.length - 1
      ? '待修订'
      : states[current.value.status],
)
function clearFile() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  file.value = undefined
  preview.value = ''
}
function choose(r?: Run) {
  if (!r || busy.value) return
  clearFile()
  current.value = r
  index.value = Math.max(0, r.rounds.length - 1)
  error.value = ''
  dialog.value?.close()
  if (r.status === 'running') follow(r)
}
async function refresh() {
  const info = await request('health', health)
  max.value = info.max_mb
  localReady.value = info.trellis
  cloudReady.value = info.tripo
  gatewayReady.value = info.gateway
  region.value = info.region
}
function follow(r: Run) {
  clearTimeout(timer)
  busy.value = true
  progress.value = names[r.mode] + ' · ' + r.reason
  timer = window.setTimeout(async () => {
    try {
      const next = await request('runs/' + r.id, run)
      recent.value = recent.value.map((x) => (x.id === next.id ? next : x))
      busy.value = false
      choose(next)
    } catch {
      busy.value = false
      error.value = '任务状态暂不可用。请刷新历史记录，避免重复提交。'
    }
  }, 2500)
}
function select(input?: File) {
  if (!input || busy.value) return
  if (!['image/png', 'image/jpeg'].includes(input.type) || input.size > max.value * 1024 * 1024) {
    error.value = '仅支持 ' + max.value + ' MB 以内的 PNG 或 JPG 图片'
    return
  }
  clearFile()
  file.value = input
  preview.value = URL.createObjectURL(input)
  error.value = ''
}
function change() {
  select(picker.value?.files?.[0])
  if (picker.value) picker.value.value = ''
}
function open(name: 'history' | 'report') {
  panel.value = name
  dialog.value?.showModal()
}
async function init() {
  try {
    await refresh()
    const [sample, list] = await Promise.all([request('runs/demo', run), request('runs', run.array())])
    demo.value = sample
    recent.value = list
    online.value = true
    choose(list.find((r) => r.status === 'running') ?? list[0] ?? sample)
  } catch {
    error.value = '无法读取本地任务，请检查服务后重试'
  }
}
async function generate(resume = false) {
  if (busy.value) return
  const target = resume ? current.value!.mode : mode.value
  const cloud = target === 'tripo' || target === 'gateway' ? target : undefined
  if (
    cloud &&
    !window.confirm(
      resume
        ? '仅查询并下载已有的 Tripo 结果，不重新提交。' +
            (target === 'gateway' ? '将通过明文 HTTP 向 47.120.44.134 发送令牌。' : '') +
            '是否继续？'
        : target === 'gateway'
          ? '将通过明文 HTTP 向 47.120.44.134 发送当前参考图和鉴权令牌，创建 1 次可能收费的任务（v3.1、50 万面、2K）。是否继续？'
          : '将当前参考图片上传至 Tripo ' + region.value + ' 并创建一次可能收费的任务。是否继续？',
    )
  )
    return
  busy.value = true
  progress.value = '正在提交至' + names[target]
  error.value = ''
  try {
    const body = new FormData()
    if (!resume && file.value) body.append('file', file.value)
    else if (!resume && current.value && current.value.id !== 'demo') {
      const res = await fetch('/api/runs/' + current.value.id + '/input.png')
      if (!res.ok) throw new Error('未找到之前的图片，请重新选择')
      body.append('file', await res.blob(), current.value.name)
    }
    const result = await request(
      resume ? 'runs/' + current.value!.id + '/resume' : 'runs?mode=' + target,
      run,
      body,
      cloud,
    )
    recent.value = [result, ...recent.value.filter((r) => r.id !== result.id)].slice(0, 50)
    busy.value = false
    choose(result)
  } catch (err) {
    error.value = err instanceof Error ? err.message : '生成失败，请重试'
    busy.value = false
  }
}
onMounted(init)
onBeforeUnmount(() => {
  clearFile()
  clearTimeout(timer)
})
</script>
<template>
  <header>
    <div class="bar">
      <div class="brand"><img src="/logo.svg" alt="" />Forma</div>
      <div class="divider"></div>
      <span class="tagline">图生三维工作台</span>
      <div class="spacer"></div>
      <span class="network" :class="{ ok: online }">{{ online ? '本地服务在线' : '连接中' }}</span>
      <button class="outline" :disabled="busy" @click="open('history')"><History />历史记录</button>
    </div>
  </header>
  <main>
    <div class="heading">
      <h1>模型工作台</h1>
      <span class="badge" v-if="current"><Layers />当前结果 · {{ names[current.mode] }}</span>
    </div>
    <div v-if="error" class="error" role="alert">
      {{ error }}<button @click="online ? (error = '') : init()">{{ online ? '关闭' : '重试' }}</button>
    </div>
    <div class="layout">
      <aside>
        <section class="card input">
          <div class="row">
            <h2><Photo />参考图片</h2>
            <button class="text" :disabled="busy" @click="choose(demo)"><RotateCcw />使用示例</button>
          </div>
          <div class="photo" @dragover.prevent @drop.prevent="select($event.dataTransfer?.files[0])">
            <img
              v-if="current"
              :src="preview || '/api/runs/' + current.id + '/input.png'"
              alt="输入参考图"
            />
            <button class="swap" :disabled="busy" @click="picker?.click()"><Upload />更换图片</button>
          </div>
          <input ref="picker" type="file" accept="image/png,image/jpeg" hidden @change="change" />
          <div class="filename">
            <span>{{ file?.name || current?.name }}</span><small>≤ {{ max }} MB</small>
          </div>
          <div class="provider">
            <label for="backend">生成引擎</label
            ><select id="backend" v-model="mode" :disabled="busy">
              <option value="trellis">TRELLIS · 本地</option>
              <option value="gateway">Tripo · V9-4 网关</option>
              <option value="tripo">Tripo · 官方</option>
              <option value="mock">模拟示例</option>
            </select>
            <button title="刷新引擎状态" @click="refresh().catch(() => (error = '状态刷新失败'))">
              <RefreshCw />
            </button>
          </div>
          <button
            class="primary"
            :disabled="
              busy ||
              !online ||
              (mode === 'gateway' && !gatewayReady) ||
              (mode === 'tripo' && !cloudReady) ||
              (mode === 'trellis' && !localReady)
            "
            @click="generate()"
          >
            <LoaderCircle v-if="busy" class="spin" /><Sparkles v-else />{{
              busy
                ? '正在运行…'
                : mode === 'gateway'
                  ? '确认并提交至网关'
                  : mode === 'tripo'
                    ? '确认并提交至 Tripo'
                    : '生成三维模型'
            }}
          </button>
          <p class="note"><Info />{{ notices }}</p>
          <button
            class="text"
            v-if="
              (current?.mode === 'tripo' || current?.mode === 'gateway') &&
              current.status === 'failed' &&
              current.task_id &&
              !file
            "
            :disabled="busy"
            @click="generate(true)"
          >
            继续查询原任务
          </button>
        </section>
        <section class="card flow">
          <div class="row">
            <h2><Workflow />执行流程</h2>
            <small v-if="current">{{ names[current.mode] }}</small>
          </div>
          <div v-if="busy || file" class="pending">
            {{ busy ? progress : '新图片已选，当前仍显示上次结果。' }}
          </div>
          <div v-else-if="current?.status === 'failed'" class="pending">{{ current.reason }}</div>
          <ol v-else-if="current && current.mode !== 'mock'">
            <li v-for="stage in ['图片校验', '单次模型生成', 'GLB 文件校验']" :key="stage">
              <i><Check /></i>{{ stage }}<small>已完成</small>
            </li>
          </ol>
          <ol v-else-if="current">
            <li
              v-for="(stage, i) in stages"
              :key="stage"
              :class="{ skip: i === 3 && current.rounds.length < 2 }"
            >
              <i><Check v-if="i !== 3 || current.rounds.length > 1" /></i>{{ stage
              }}<small>{{
                i === 3
                  ? current.rounds.length > 1
                    ? current.rounds.length - 1 + ' 次修订'
                    : '未执行'
                  : '已完成'
              }}</small>
            </li>
          </ol>
        </section>
      </aside>
      <article>
        <section class="card viewer">
          <div class="row">
            <h2><Box />三维预览</h2>
            <div class="spacer"></div>
            <select v-if="round && current?.mode === 'mock'" v-model="index" aria-label="切换迭代轮次">
              <option v-for="(r, i) in current?.rounds" :key="r.iteration" :value="i">
                第 {{ r.iteration }} 轮
              </option>
            </select>
            <a v-if="round" class="outline" :href="url" download><Download />下载 GLB</a>
          </div>
          <ModelView v-if="round" :url="url" :vertex-mesh="current?.mode === 'trellis'" />
          <div v-else class="empty">{{ busy ? progress : current?.reason || '等待加载示例模型' }}</div>
        </section>
        <section class="card results">
          <div class="row">
            <h2><ChartNoAxesColumn />{{ current?.mode === 'mock' ? '对照评估' : '生成结果' }}</h2>
            <span v-if="current" class="status" :class="{ pass: round?.passed }">{{ status }}</span>
            <div class="spacer"></div>
            <button class="text" :disabled="!current" @click="open('report')">
              查看报告<ChevronRight />
            </button>
          </div>
          <p v-if="current?.mode !== 'mock'" class="pending">
            {{ current?.reason }}
            <span v-if="current?.generation?.seconds">
              · {{ current.generation.seconds }} 秒 · 峰值 {{ current.generation.peak_mib }} MiB</span
            >
          </p>
          <div v-else-if="current && round?.compare_report" class="metrics">
            <div v-for="[key, label] in metrics" :key="key">
              <small>{{ label }}</small>
              <div class="value">
                {{ round.compare_report[key].toFixed(2) }}
                <span
                  >目标 {{ key === 'lpips' ? '≤' : '≥' }} {{ current.thresholds[key]?.toFixed(2) }}</span
                >
              </div>
              <div class="track">
                <b :style="{ width: Math.min(100, round.compare_report[key] * 100) + '%' }"></b>
              </div>
            </div>
          </div>
        </section>
      </article>
    </div>
  </main>
  <dialog ref="dialog" @click.self="dialog?.close()">
    <div class="modal">
      <div class="row">
        <h2>
          {{ panel === 'history' ? '历史记录' : current?.mode === 'mock' ? '模拟评估报告' : '生成记录' }}
        </h2>
        <button aria-label="关闭" @click="dialog?.close()"><X /></button>
      </div>
      <template v-if="panel === 'history'">
        <p v-if="!recent.length">暂无生成记录，运行一次后会保存在本机。</p>
        <button v-for="r in recent" :key="r.id" class="entry" @click="choose(r)">
          <img :src="'/api/runs/' + r.id + '/input.png'" alt="" /><span
            >{{ r.name
            }}<small
              >{{ names[r.mode] }} · {{ new Date(r.created).toLocaleString() }} ·
              {{ states[r.status] }}</small
            ></span
          ><ChevronRight />
        </button>
      </template>
      <template v-else-if="current && current.mode !== 'mock'">
        <h3>{{ names[current.mode] }}</h3>
        <p>{{ current.reason }}</p>
        <p v-if="current.task_id">Tripo 任务编号 {{ current.task_id }}</p>
        <p v-for="(val, key) in current.generation" :key="key">{{ key }} · {{ val }}</p>
        <small>未进行相似度或物理检查，需人工验收。</small>
      </template>
      <template v-else-if="current">
        <p>{{ current.reason }}。本报告使用预设数据，未执行真实的视觉分析、渲染或物理检查。</p>
        <template v-if="current.analysis"
          ><h3>{{ current.analysis.subject }}</h3>
          <p>{{ current.analysis.proportions }} · {{ current.analysis.viewpoint }}</p>
          <p>{{ current.analysis.occlusions.join('、') }}</p>
          <p v-for="h in current.analysis.unseen_hypotheses" :key="h.part">
            {{ h.part }}。{{ h.evidence }}
          </p></template
        >
        <div v-for="r in current.rounds" :key="r.iteration" class="report">
          <b>第 {{ r.iteration }} 轮 · {{ r.passed ? '模拟达标' : '未达标' }}</b>
          <p><RefreshCw /> {{ r.revision_action || '使用初始参数生成模型' }}</p>
          <small v-for="[key, label] in metrics" :key="key"
            >{{ label }} {{ r.compare_report?.[key].toFixed(2) }}&ensp;</small
          >
        </div>
      </template>
    </div>
  </dialog>
</template>
