// Forma solid program. Three.js r180. Model units: longest side 2, Y up, +Z front.
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'

function curl(mirror) {
  const vertices = [],
    triangles = [],
    rings = 68,
    sides = 16
  for (let i = 0; i <= rings; i++) {
    const t = i / rings,
      a = t * 6.7 - 1.25,
      r = 0.415 - 0.318 * t
    const radius = 0.087 - 0.065 * t
    for (let j = 0; j < sides; j++) {
      const b = (j * 2 * Math.PI) / sides,
        d = r + radius * Math.cos(b)
      vertices.push((mirror ? -1 : 1) * Math.cos(a) * d, Math.sin(a) * d, radius * Math.sin(b))
      if (i === rings) continue
      const x = i * sides + j,
        y = i * sides + ((j + 1) % sides)
      triangles.push(x, x + sides, y, y, x + sides, y + sides)
    }
  }
  for (let i = 1; i < sides - 1; i++) {
    const last = rings * sides
    triangles.push(0, i, i + 1, last, last + i + 1, last + i)
  }
  if (mirror) triangles.reverse()
  const g = new THREE.BufferGeometry()
  g.setIndex(triangles)
  g.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  g.computeVertexNormals()
  return g
}

function solid(kind) {
  let g
  switch (kind) {
    case 'box':
      g = new THREE.BoxGeometry()
      break
    case 'round':
      g = new RoundedBoxGeometry(1, 1, 1, 3, 0.075)
      break
    case 'ball':
      g = new THREE.SphereGeometry(0.5, 32, 20)
      break
    case 'drum':
    case 'rod':
    case 'taper':
      g = new THREE.CylinderGeometry(kind === 'taper' ? 0.275 : 0.5, 0.5, 1, 32)
      break
    case 'roof': {
      g = new THREE.BoxGeometry()
      const a = g.attributes.position
      for (let i = 0; i < a.count; i++)
        if (a.getY(i) > 0) a.setXYZ(i, a.getX(i) * 0.68, 0.5, a.getZ(i) * 0.68)
      g.computeVertexNormals()
      break
    }
    case 'arch': {
      const shape = new THREE.Shape()
      shape.moveTo(-0.5, -0.5)
      shape.lineTo(0.5, -0.5)
      shape.lineTo(0.5, 0.18)
      shape.absellipse(0, 0.18, 0.5, 0.32, 0, Math.PI, false, 0)
      shape.lineTo(-0.5, -0.5)
      g = new THREE.ExtrudeGeometry(shape, { depth: 1, curveSegments: 16, bevelEnabled: false })
      break
    }
    case 'ring':
      g = new THREE.TorusGeometry(0.455, 0.045, 12, 48)
      break
    case 'curl':
    case 'curlR':
      g = curl(kind === 'curlR')
      break
    default:
      throw new Error('unknown shape')
  }
  g.center()
  const size = g.boundingBox.getSize(new THREE.Vector3())
  g.scale(1 / size.x, 1 / size.y, 1 / size.z)
  return g
}

export function assemble(program) {
  const group = new THREE.Group(),
    solids = new Map(),
    materials = new Map()
  group.name = program.title
  for (const [name, [color, metalness, roughness, pattern]] of Object.entries(program.materials)) {
    const m = new THREE.MeshStandardMaterial({ color, metalness, roughness })
    m.name = name
    m.userData.pattern = pattern
    materials.set(name, m)
  }
  for (const [kind, name, finish, center, size, angles, repeat = [1, 0, 0, 0]] of program.parts) {
    if (!solids.has(kind)) solids.set(kind, solid(kind))
    for (let i = 0; i < repeat[0]; i++) {
      const piece = new THREE.Mesh(solids.get(kind), materials.get(finish))
      piece.name = name + '_' + (group.children.length + 1)
      piece.userData.shape = kind
      if (kind === 'rod') {
        const a = new THREE.Vector3(...center),
          b = new THREE.Vector3(...size)
        piece.position.lerpVectors(a, b, 0.5)
        piece.scale.set(angles, a.distanceTo(b), angles)
        piece.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.sub(a).normalize())
      } else {
        piece.position.fromArray(center)
        piece.scale.fromArray(size)
        piece.rotation.set(...angles.map(THREE.MathUtils.degToRad))
      }
      piece.position.addScaledVector(new THREE.Vector3(...repeat.slice(1)), i)
      group.add(piece)
    }
  }
  const box = new THREE.Box3().setFromObject(group, true)
  let factor = 2 / Math.max(...box.getSize(new THREE.Vector3()).toArray())
  for (const shifts of program.adjustments ?? []) {
    for (const [index, delta] of Object.entries(shifts)) {
      group.children[Number(index)].position.addScaledVector(new THREE.Vector3(...delta), 1 / factor)
    }
    box.setFromObject(group, true)
    factor = 2 / Math.max(...box.getSize(new THREE.Vector3()).toArray())
  }
  const pivot = box.getCenter(new THREE.Vector3())
  pivot.y = box.min.y
  group.scale.setScalar(factor)
  group.position.copy(pivot).multiplyScalar(-factor)
  group.updateMatrixWorld(true)
  return group
}
