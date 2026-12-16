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
import RepairReport from './RepairReport.vue'
import RetopoPanel from './RetopoPanel.vue'
const autoRepair = ref(true),
  repairReady = ref(false),
  glbMax = ref(128),
  category = ref('auto'),
  glbPicker = ref<HTMLInputElement>()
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
const names = {
  codex: 'Codex 代码建模',
  trellis: 'TRELLIS 本地',
  tripo: 'Tripo 官方',
  gateway: 'Tripo 网关',
  mock: '模拟示例',
  repair: '本地网格修复',
}
const notices = computed(
  () =>
    ({
      codex: 'Codex 根据参考图编写 Three.js 模型。本机检查几何后转译成 .blend，复检 UV、贴图与拓扑。',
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
const patch = ref<{ base: string; model: string }>()
const linkedId = new URLSearchParams(location.search).get('retopo')
const patchBase = computed(() => '/api/runs/' + current.value?.id + '/retopo/' + round.value?.iteration)
const url = computed(() =>
  patch.value?.base === patchBase.value
    ? patch.value.model
    : '/api/runs/' + current.value?.id + '/' + round.value?.model_path,
)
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
    : current.value.repair && current.value.status !== 'running'
      ? {
          pending: '待检测',
          checked: '已检测',
          accepted: '修复通过',
          reverted: '已回退',
          clean: '已跳过',
          failed: '保留原版',
          review: '待复核',
        }[current.value.repair.state]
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
  if (current.value?.id !== r.id) patch.value = undefined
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
  repairReady.value = info.repair_ready
  if (!repairReady.value) autoRepair.value = false
  glbMax.value = info.glb_mb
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
    const params = new URLSearchParams(location.search)
    const id = params.get('retopo')
    if (id && /^[a-f0-9]{32}$/.test(id)) {
      const chosen = await request('runs/' + id, run)
      choose(chosen)
      const it = chosen.rounds.findIndex((r) => r.iteration === Number(params.get('iteration')))
      if (it >= 0) index.value = it
    } else choose(list.find((r) => r.status === 'running') ?? list[0] ?? sample)
  } catch {
    error.value = '无法读取本地任务，请检查服务后重试'
  }
}
async function generate(resume = false) {
  if (busy.value) return
  const target = resume ? current.value!.mode : mode.value
  if (target === 'repair' || (!file.value && current.value?.mode === 'repair' && !resume)) return
  const cloud = target === 'tripo' || target === 'gateway' || target === 'codex' ? target : undefined
  if (
    cloud &&
    !window.confirm(
      target === 'codex'
        ? '将所选图片发送至 Codex，使用已登录的 ChatGPT 账户额度生成代码模型。是否继续？'
        : resume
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
      resume
        ? 'runs/' + current.value!.id + '/resume'
        : 'runs?mode=' +
            target +
            (target === 'trellis'
              ? '&auto_repair=' + autoRepair.value + '&category=' + category.value
              : ''),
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
async function repair(imported?: File, checkOnly = false) {
  if (busy.value || !repairReady.value) return
  const body = new FormData()
  const params = new URLSearchParams({ category: category.value, check_only: String(checkOnly) })
  if (imported) {
    if (!imported.name.toLowerCase().endsWith('.glb') || imported.size > glbMax.value * 1024 * 1024) {
      error.value = '请选择 ' + glbMax.value + ' MB 以内的 GLB'
      return
    }
    body.append('file', imported)
  } else {
    if (!current.value || !round.value) return
    params.set('source_id', current.value.id)
    params.set('iteration', String(round.value.iteration))
  }
  progress.value = '正在本机创建独立版本…'
  busy.value = true
  error.value = ''
  try {
    if (!imported && patch.value?.base === patchBase.value && !url.value.endsWith('/0/model.glb')) {
      const active = await fetch(url.value, { signal: AbortSignal.timeout(45000) })
      if (!active.ok) throw Error('当前局部版本无法读取，已停止全局检测')
      params.delete('source_id')
      params.delete('iteration')
      body.append(
        'file',
        await active.blob(),
        'Forma-' + current.value?.id.slice(0, 8) + '-R' + url.value.split('/').at(-2) + '.glb',
      )
    }
    const next = await request('repairs?' + params.toString(), run, body)
    recent.value = [next, ...recent.value].slice(0, 50)
    busy.value = false
    choose(next)
  } catch (err) {
    error.value = err instanceof Error ? err.message : '修复请求失败'
    busy.value = false
  }
}
function importMesh() {
  const item = glbPicker.value?.files?.[0]
  if (item) void repair(item)
  if (glbPicker.value) glbPicker.value.value = ''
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
              v-if="preview || (current && current.mode !== 'repair')"
              :src="preview || '/api/runs/' + current?.id + '/input.png'"
              alt="输入参考图"
            />
            <div v-else class="mesh-placeholder"><Box />本地模型 · 无参考图</div>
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
              <option value="codex">Codex · Three.js → Blender</option>
              <option value="gateway">Tripo · V9-4 网关</option>
              <option value="tripo">Tripo · 官方</option>
              <option value="mock">模拟示例</option>
            </select>
            <button title="刷新引擎状态" @click="refresh().catch(() => (error = '状态刷新失败'))">
              <RefreshCw />
            </button>
          </div>
          <label v-if="mode === 'trellis'" class="auto-check"
            ><input v-model="autoRepair" type="checkbox" :disabled="busy || !repairReady" />
            生成后自动检测并修复</label
          >
          <button
            class="primary"
            :disabled="
              busy ||
              !online ||
              (!file && current?.mode === 'repair') ||
              (mode === 'gateway' && !gatewayReady) ||
              (mode === 'tripo' && !cloudReady) ||
              (mode === 'codex' && !file) ||
              (mode === 'trellis' && !localReady)
            "
            @click="generate()"
          >
            <LoaderCircle v-if="busy" class="spin" /><Sparkles v-else />{{
              busy
                ? '正在运行…'
                : mode === 'codex'
                  ? '确认并生成代码模型'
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
        <section class="card mesh-panel">
          <div class="row">
            <h2><Layers />网格修复</h2>
            <small>仅本机</small>
          </div>
          <label
            >修复策略<select v-model="category" :disabled="busy" aria-label="修复策略">
              <option value="auto">自动识别</option>
              <option value="sculpture">雕塑 · 曲面</option>
              <option value="building">建筑 · 棱面</option>
              <option value="general">通用 · 保守补面</option>
            </select></label
          >
          <input
            type="file"
            ref="glbPicker"
            hidden
            accept=".glb,model/gltf-binary"
            @change="importMesh"
          />
          <button class="outline" :disabled="busy || !repairReady || !!file" @click="glbPicker?.click()">
            <Upload />导入 GLB 并检测修复
          </button>
          <div class="mesh-actions">
            <button
              :disabled="busy || !repairReady || !round || !!file"
              @click="repair(undefined, true)"
            >
              仅检测
            </button>
            <button :disabled="busy || !repairReady || !round || !!file" @click="repair()">
              修复当前版本
            </button>
          </div>
          <p>
            {{
              repairReady
                ? '保留原版，异常时自动回退。支持 ' + glbMax + ' MB 内的静态 GLB。'
                : '本地修复环境未就绪，请运行 setup.ps1。'
            }}
          </p>
          <div v-if="busy" class="pending" aria-live="polite">{{ progress }}</div>
        </section>
        <section class="card flow" v-if="!current?.repair">
          <div class="row">
            <h2><Workflow />执行流程</h2>
            <small v-if="current">{{ names[current.mode] }}</small>
          </div>
          <div v-if="busy || file" class="pending">
            {{ busy ? progress : '新图片已选，当前仍显示上次结果。' }}
          </div>
          <div v-else-if="current?.status === 'failed'" class="pending">{{ current.reason }}</div>
          <ol v-else-if="current && current.mode !== 'mock'">
            <li
              v-for="stage in current.mode === 'codex'
                ? ['Three.js 建模', '几何完整性检查', 'Blender 转译', 'UV、贴图及拓扑复检']
                : ['图片校验', '单次模型生成', 'GLB 文件校验']"
              :key="stage"
            >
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
            <select v-if="current?.repair && round" v-model="index" aria-label="预览版本">
              <option v-for="(r, i) in current.rounds" :key="r.iteration" :value="i">
                {{ i === 0 ? '原版' : '修复版' }}
              </option>
            </select>
            <select
              v-else-if="round && current?.mode === 'mock'"
              v-model="index"
              aria-label="切换迭代轮次"
            >
              <option v-for="(r, i) in current?.rounds" :key="r.iteration" :value="i">
                第 {{ r.iteration }} 轮
              </option>
            </select>
            <a
              v-if="round && current?.mode === 'codex'"
              class="outline"
              :href="'/api/runs/' + current.id + '/code/model.blend'"
              download
              ><Download />.blend</a
            >
            <a v-if="round" class="outline" :href="url" download><Download />下载 GLB</a>
          </div>
          <ModelView v-if="round" :url="url" :vertex-mesh="current?.mode === 'trellis'" />
          <div v-else class="empty">{{ busy ? progress : current?.reason || '等待加载示例模型' }}</div>
        </section>
        <RetopoPanel
          v-if="round && current?.mode === 'trellis' && current.status === 'generated' && !file"
          :key="patchBase"
          :base="patchBase"
          :deep="current.id === linkedId"
          @model="patch = $event"
        />
        <section class="card results">
          <div class="row">
            <h2><ChartNoAxesColumn />{{ current?.mode === 'mock' ? '对照评估' : '生成结果' }}</h2>
            <span v-if="current" class="status" :class="{ pass: round?.passed }">{{ status }}</span>
            <div class="spacer"></div>
            <button class="text" :disabled="!current" @click="open('report')">
              查看报告<ChevronRight />
            </button>
          </div>
          <RepairReport v-if="current?.repair" :key="current.id" :run="current" />
          <p v-else-if="current?.mode !== 'mock'" class="pending">
            {{ current?.reason }}
            <span v-if="current?.mode === 'codex' && current.generation">
              · {{ current.generation.objects }} 个实体 · {{ current.generation.triangles }} 个三角面 ·
              {{ current.generation.textures }} 张内嵌纹理
            </span>
            <span v-else-if="current?.generation?.seconds">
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
          <img v-if="r.mode !== 'repair'" :src="'/api/runs/' + r.id + '/input.png'" alt="" /><Box
            v-else
          /><span
            >{{ r.name
            }}<small
              >{{ names[r.mode] }} · {{ new Date(r.created).toLocaleString() }} ·
              {{ r.repair && r.status !== 'running' ? r.reason : states[r.status] }}</small
            ></span
          ><ChevronRight />
        </button>
      </template>
      <template v-else-if="current && current.mode !== 'mock'">
        <h3>{{ names[current.mode] }}</h3>
        <template v-if="current.mode === 'codex'">
          <p>{{ current.generation?.assumptions }}</p>
          <p v-if="current.status === 'generated'">按独立实体检查。装配接缝和未见部分需要人工确认。</p>
          <p
            v-for="fileName in [
              'model.mjs',
              'program.json',
              'geometry.json',
              'audit.json',
              'preview.png',
            ]"
            :key="fileName"
          >
            <a :href="'/api/runs/' + current.id + '/code/' + fileName" download>{{ fileName }}</a>
          </p>
        </template>
        <p>{{ current.reason }}</p>
        <p v-if="current.task_id">Tripo 任务编号 {{ current.task_id }}</p>
        <p v-for="(val, key) in current.generation" :key="key">{{ key }} · {{ val }}</p>
        <RepairReport v-if="current.repair" :run="current" detailed />
        <small v-else>未进行相似度或物理检查，需人工验收。</small>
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
