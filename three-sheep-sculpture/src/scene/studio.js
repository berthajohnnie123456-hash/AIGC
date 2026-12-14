import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const FOV = 27;
const VIEW_DIR = new THREE.Vector3(0.018, 0.1, 1).normalize();
const INITIAL_TARGET = new THREE.Vector3(0.0, 2.07, 0.03);

/**
 * Builds the dark museum stage: renderer, environment reflections, key/rim
 * spotlights, a low polished plinth, floor shadow catcher and orbit controls.
 */
export function createStudio(canvas) {
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: 'high-performance',
    preserveDrawingBuffer: true,
  });
  let cssWidth = window.innerWidth;
  let cssHeight = window.innerHeight;
  // Start at 1x on desktop even on HiDPI screens, while small viewports (whose
  // pixel budget is tiny) start sharper. The adaptive loop in main.js then
  // raises or lowers this to hold a smooth frame rate.
  let pixelRatio = Math.min(
    window.devicePixelRatio || 1,
    1.5,
    Math.max(1.0, Math.sqrt(1.6e6 / Math.max(1, cssWidth * cssHeight))),
  );
  renderer.setPixelRatio(pixelRatio);
  renderer.setSize(cssWidth, cssHeight, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.98;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x060504);
  scene.fog = new THREE.FogExp2(0x060504, 0.042);

  const camera = new THREE.PerspectiveCamera(FOV, window.innerWidth / window.innerHeight, 0.1, 80);
  camera.position.set(0.2, 3.3, 10.7);

  // Soft studio reflections for the metal, tinted by the lights below.
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envScene = new RoomEnvironment();
  const envTarget = pmrem.fromScene(envScene, 0.04);
  scene.environment = envTarget.texture;
  scene.environmentIntensity = 0.58;
  pmrem.dispose();
  envScene.traverse((obj) => {
    if (obj.isMesh) {
      obj.geometry?.dispose();
      if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose());
      else obj.material?.dispose();
    }
  });

  /* ----------------------------- Lighting ------------------------------ */

  // Three lights only: a warm shadow-casting key from upper left, a warm
  // counter-rim from behind right, and low cool hemisphere ambient. The PMREM
  // environment supplies the rest of the metallic reflections.
  const hemisphere = new THREE.HemisphereLight(0x7d8ca6, 0x160e08, 0.24);
  scene.add(hemisphere);

  const key = new THREE.SpotLight(0xffd1a0, 880, 36, 0.52, 0.88, 2);
  key.position.set(-4.5, 8.4, 6.8);
  key.target.position.set(0.0, 2.1, 0.0);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.camera.near = 3;
  key.shadow.camera.far = 27;
  key.shadow.bias = -0.0005;
  key.shadow.normalBias = 0.045;
  scene.add(key, key.target);

  const rim = new THREE.SpotLight(0xffdcb2, 430, 34, 0.56, 0.92, 2);
  rim.position.set(4.8, 6.6, -6.2);
  rim.target.position.set(0.0, 2.45, 0.0);
  scene.add(rim, rim.target);

  /* ------------------------------ Stage -------------------------------- */

  const floor = new THREE.Mesh(
    new THREE.CircleGeometry(38, 96),
    new THREE.MeshStandardMaterial({
      color: 0x070605,
      roughness: 0.95,
      metalness: 0.04,
      envMapIntensity: 0.12,
    }),
  );
  floor.name = 'museum-floor';
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.16;
  floor.receiveShadow = true;
  scene.add(floor);

  const plinthProfile = [
    new THREE.Vector2(0.0, -0.16),
    new THREE.Vector2(3.12, -0.16),
    new THREE.Vector2(3.21, -0.13),
    new THREE.Vector2(3.25, -0.075),
    new THREE.Vector2(3.21, -0.02),
    new THREE.Vector2(3.13, 0.01),
    new THREE.Vector2(3.06, 0.015),
    new THREE.Vector2(0.0, 0.015),
  ];
  const plinth = new THREE.Mesh(
    new THREE.LatheGeometry(plinthProfile, 128),
    new THREE.MeshStandardMaterial({
      color: 0x17110c,
      roughness: 0.56,
      metalness: 0.38,
      envMapIntensity: 0.55,
    }),
  );
  plinth.name = 'museum-plinth';
  plinth.receiveShadow = true;
  plinth.castShadow = true;
  scene.add(plinth);

  /* ----------------------------- Controls ------------------------------ */

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(INITIAL_TARGET);
  controls.enableDamping = true;
  controls.dampingFactor = 0.07;
  controls.enablePan = false;
  controls.rotateSpeed = 0.62;
  controls.zoomSpeed = 0.72;
  controls.minDistance = 5.2;
  controls.maxDistance = 22;
  controls.minPolarAngle = 0.42;
  controls.maxPolarAngle = 1.62;

  let sculptureSize = new THREE.Vector3(5.3, 4.7, 3.4);

  function fitDistance(aspect) {
    const halfFov = Math.tan(THREE.MathUtils.degToRad(FOV / 2));
    const fitHeight = (sculptureSize.y * 0.5) / halfFov;
    const fitWidth = (sculptureSize.x * 0.5) / (halfFov * aspect);
    return Math.max(fitHeight * 1.22, fitWidth * 1.12) + 0.36;
  }

  function initialCameraPosition() {
    return INITIAL_TARGET.clone().addScaledVector(VIEW_DIR, fitDistance(camera.aspect));
  }

  function applyInitialView() {
    controls.target.copy(INITIAL_TARGET);
    camera.position.copy(initialCameraPosition());
    camera.lookAt(controls.target);
    controls.update();
  }

  function setSculptureBounds(bounds) {
    bounds.getSize(sculptureSize);
    applyInitialView();
  }

  function resize(width, height) {
    cssWidth = width;
    cssHeight = height;
    renderer.setPixelRatio(pixelRatio);
    renderer.setSize(width, height, false);
    camera.aspect = width / Math.max(1, height);
    camera.updateProjectionMatrix();
  }

  function maxPixelRatio() {
    return Math.min(window.devicePixelRatio || 1, 1.5);
  }

  function setPixelRatio(next) {
    const clamped = Math.max(0.8, Math.min(maxPixelRatio(), next));
    if (Math.abs(clamped - pixelRatio) < 0.005) return pixelRatio;
    pixelRatio = clamped;
    renderer.setPixelRatio(pixelRatio);
    renderer.setSize(cssWidth, cssHeight, false);
    return pixelRatio;
  }

  function render() {
    controls.update();
    // One-off renders (capture, first frame) always refresh the shadow map.
    renderer.shadowMap.needsUpdate = true;
    renderer.render(scene, camera);
  }

  return {
    renderer,
    scene,
    camera,
    controls,
    lights: { key, rim, hemisphere },
    floor,
    plinth,
    target: INITIAL_TARGET,
    viewDir: VIEW_DIR,
    fitDistance,
    initialCameraPosition,
    applyInitialView,
    setSculptureBounds,
    resize,
    setPixelRatio,
    getPixelRatio: () => pixelRatio,
    maxPixelRatio,
    render,
  };
}
