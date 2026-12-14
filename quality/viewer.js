import * as T from '../web/node_modules/three/build/three.module.js'
import { GLTFLoader } from '../web/node_modules/three/examples/jsm/loaders/GLTFLoader.js'
import { OrbitControls } from '../web/node_modules/three/examples/jsm/controls/OrbitControls.js'

window.inspectModel = async (name) => {
  const dialog = document.getElementById('viewer'), host = dialog.querySelector('div')
  dialog.showModal()
  host.textContent='载入中…'
  let renderer, controls, model, observer
  dialog.onclose=()=>{
    observer?.disconnect()
    controls?.dispose()
    model?.traverse(o=>{
      if(o.isMesh){o.geometry.dispose();o.material.map?.dispose();o.material.dispose()}
    })
    renderer?.dispose()
    renderer?.forceContextLoss()
    host.replaceChildren()
  }
  try {
    renderer=new T.WebGLRenderer({antialias:true})
    renderer.setPixelRatio(Math.min(2,devicePixelRatio))
    renderer.setClearColor(0xe8eaec)
    const scene=new T.Scene()
    const camera=new T.PerspectiveCamera(31,1,.01,100)
    const bytes=Uint8Array.from(atob(document.getElementById('data-'+name).textContent),c=>c.charCodeAt(0))
    model=(await new GLTFLoader().parseAsync(bytes.buffer,'')).scene
    if(!dialog.open)return
    scene.add(model,new T.HemisphereLight(0xfff8eb,0xdde3f0,2.15))
    const light = new T.DirectionalLight(0xfff9ed,2.25)
    light.position.set(3,5,4)
    scene.add(light)
    const back=new T.DirectionalLight(0xfff9eb,1.5)
    back.position.set(-3,2,-3)
    scene.add(back)
    host.replaceChildren(renderer.domElement)
    controls=new OrbitControls(camera,renderer.domElement)
    controls.target.copy(new T.Box3().setFromObject(model).getCenter(new T.Vector3()))
    camera.position.copy(controls.target).add(new T.Vector3(0,.4,5.2*Math.max(1,host.clientHeight/host.clientWidth)))
    controls.minDistance=1.45
    controls.maxDistance=18
    controls.update()
    const render=()=>renderer.render(scene,camera)
    controls.addEventListener('change',render)
    observer=new ResizeObserver(()=>{
      if(!host.clientHeight)return
      camera.aspect=host.clientWidth/host.clientHeight
      camera.updateProjectionMatrix()
      renderer.setSize(host.clientWidth,host.clientHeight)
      render()
    })
    observer.observe(host)
    dialog.querySelector('[data-reset]').onclick=()=>{controls.reset()}
    controls.saveState()
  }catch(e){
    host.textContent='当前环境无法启用 WebGL 预览，可关闭窗口查看下方八向渲染或下载 GLB。'
    console.error(e)
  }
}
