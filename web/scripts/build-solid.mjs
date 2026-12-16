// Only run the trusted compiler, never code returned by a model.
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { assemble } from './solid.mjs'
const root = process.argv[2]
const plan = JSON.parse(readFileSync(join(root, 'program.json'), 'utf8'))
const source = readFileSync(new URL('./solid.mjs', import.meta.url), 'utf8')
writeFileSync(
  join(root, 'model.mjs'),
  source +
    '\nexport const program = ' +
    JSON.stringify(plan, null, 2) +
    '\nexport default function createModel() { return assemble(program) }\n',
)
const model = assemble(plan),
  geometry = {},
  parts = []
for (const obj of model.children) {
  const { shape } = obj.userData,
    g = obj.geometry
  if (!Object.hasOwn(geometry, shape)) {
    const a = g.attributes.position
    geometry[shape] = {
      vertices: Array.from(a.array),
      indices: g.index ? Array.from(g.index.array) : Array.from({ length: a.count }, (_, i) => i),
    }
  }
  parts.push({ shape, name: obj.name, material: obj.material.name, matrix: obj.matrixWorld.toArray() })
}
writeFileSync(join(root, 'scene.json'), JSON.stringify({ geometry, parts, materials: plan.materials }))
