<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import * as T from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { Orbit, Scan, Maximize, Minimize, Grid2X2, Mouse, Boxes } from 'lucide-vue-next'
const props = defineProps<{ url: string; vertexMesh?: boolean }>()
const host = ref<HTMLDivElement>()
const auto = ref(false),
  gridOn = ref(true),
  full = ref(false),
  wire = ref(false)
const message = ref('正在载入模型…')
const scene = new T.Scene(),
  camera = new T.PerspectiveCamera(32, 1, 0.03, 80)
let renderer: T.WebGLRenderer | undefined,
  controls: OrbitControls | undefined,
  observer: ResizeObserver | undefined,
  model: T.Group | undefined
let generation = 0
const grid = new T.GridHelper(40, 80, 0xb0bac8, 0xb0bac8)
grid.material.transparent = true
grid.material.opacity = 0.34
const light = new T.DirectionalLight(0xfff7ed, 2.25)
light.position.set(-3, 5, 4)
const rim = new T.DirectionalLight(0xffffff, 1.7)
rim.position.set(4, 2, -3)
scene.add(grid, new T.HemisphereLight(0xffffff, 0xffeee3, 1.9), light, rim)
scene.fog = new T.Fog(0xeff1f4, 5.5, 11)
function shadow() {
  const c = document.createElement('canvas')
  c.width = c.height = 256
  const ctx = c.getContext('2d')!
  const g = ctx.createRadialGradient(128, 128, 0, 128, 128, 128)
  g.addColorStop(0, 'rgba(40,30,26,.5)')
  g.addColorStop(0.55, 'rgba(50,35,35,.17)')
  g.addColorStop(1, 'rgba(60,43,40,0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 256, 256)
  const mesh = new T.Mesh(
    new T.PlaneGeometry(3.4, 1.95),
    new T.MeshBasicMaterial({ map: new T.CanvasTexture(c), transparent: true, depthWrite: false }),
  )
  mesh.rotation.x = -Math.PI / 2
  mesh.position.set(0.07, 0.002, 0.07)
  return mesh
}
scene.add(shadow())
function reset() {
  auto.value = false
  if (!controls) return
  const y = model ? new T.Box3().setFromObject(model).getCenter(new T.Vector3()).y : 0.64
  controls.target.set(0, y, 0)
  if (props.vertexMesh) camera.position.set(2.92, y + 0.84, 3.68)
  else camera.position.set(-2.16, y + 1.28, 3.95)
  controls.update()
}
function dispose(root: T.Object3D) {
  root.traverse((o) => {
    if (o instanceof T.Mesh || o instanceof T.LineSegments) {
      o.geometry.dispose()
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        for (const tex of Object.values(m)) if (tex instanceof T.Texture) tex.dispose()
        m.dispose()
      }
    }
  })
}
let dirty = true
function invalidate() {
  dirty = true
}
function styleModel() {
  invalidate()
  model?.traverse((o) => {
    if (o instanceof T.Mesh) {
      o.material.wireframe = wire.value
      o.material.fog = false
      if (props.vertexMesh && o.material.vertexColors) {
        o.material.metalness = 0
        o.material.roughness = 0.78
      }
    }
  })
}
async function load() {
  if (!renderer) return
  const id = ++generation
  if (model) {
    scene.remove(model)
    dispose(model)
    model = undefined
  }
  message.value = '正在载入模型…'
  invalidate()
  try {
    const gltf = await new GLTFLoader().loadAsync(props.url)
    if (id !== generation) {
      dispose(gltf.scene)
      return
    }
    model = gltf.scene
    // Different providers use different world units. Normalize only the preview.
    const bounds = new T.Box3().setFromObject(model)
    const size = bounds.getSize(new T.Vector3())
    const span = Math.max(size.x, size.y, size.z)
    if (!Number.isFinite(span) || span <= 0) {
      dispose(model)
      model = undefined
      throw new Error('空网格')
    }
    const center = bounds.getCenter(new T.Vector3())
    const scale = 2 / span
    model.scale.multiplyScalar(scale)
    model.position.sub(new T.Vector3(center.x, bounds.min.y, center.z)).multiplyScalar(scale)
    scene.add(model)
    reset()
    styleModel()
    message.value = ''
  } catch {
    if (id === generation) message.value = '模型加载失败，请检查该轮 GLB 文件'
  }
}
function updateFull() {
  full.value = document.fullscreenElement === host.value
}
async function fullscreen() {
  if (document.fullscreenElement) await document.exitFullscreen()
  else await host.value?.requestFullscreen()
}
watch(() => props.url, load)
watch(wire, styleModel)
watch(gridOn, invalidate)
onMounted(() => {
  const el = host.value!
  try {
    renderer = new T.WebGLRenderer({ antialias: true, alpha: true })
  } catch {
    message.value = '当前浏览器无法使用 WebGL 2，仍可下载 GLB'
    return
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  el.prepend(renderer.domElement)
  controls = new OrbitControls(camera, renderer.domElement)
  controls.addEventListener('change', invalidate)
  controls.enableDamping = true
  controls.enablePan = false
  controls.minDistance = 2.6
  controls.maxDistance = 9
  controls.maxPolarAngle = Math.PI * 0.94
  reset()
  observer = new ResizeObserver(() => {
    const aspect = el.clientWidth / el.clientHeight
    camera.aspect = aspect
    camera.fov = Math.max(32, Math.min(63, 35 / aspect))
    camera.updateProjectionMatrix()
    renderer?.setSize(el.clientWidth, el.clientHeight)
    invalidate()
  })
  observer.observe(el)
  document.addEventListener('fullscreenchange', updateFull)
  renderer.setAnimationLoop(() => {
    if (!controls || !renderer) return
    controls.autoRotate = auto.value
    controls.update()
    if (!dirty) return
    dirty = false
    grid.visible = gridOn.value
    renderer.render(scene, camera)
  })
  load()
})
onBeforeUnmount(() => {
  generation++
  observer?.disconnect()
  document.removeEventListener('fullscreenchange', updateFull)
  renderer?.setAnimationLoop(null)
  controls?.removeEventListener('change', invalidate)
  controls?.dispose()
  dispose(scene)
  renderer?.dispose()
})
</script>
<template>
  <div ref="host" class="viewport">
    <div class="modes">
      <button :class="{ active: !wire }" @click="wire = false">实体</button
      ><button :class="{ active: wire }" @click="wire = true">线框</button>
    </div>
    <div class="tools">
      <button title="自动旋转" :aria-pressed="auto" @click="auto = !auto"><Orbit /></button>
      <button title="显示网格" :aria-pressed="gridOn" @click="gridOn = !gridOn"><Grid2X2 /></button>
      <button title="重置视角" @click="reset"><Scan /></button>
      <button title="切换全屏" @click="fullscreen"><Minimize v-if="full" /><Maximize v-else /></button>
    </div>
    <div class="hint"><Mouse /> 拖动旋转 · 滚轮缩放</div>
    <div v-if="message" class="loading"><Boxes />{{ message }}</div>
  </div>
</template>
