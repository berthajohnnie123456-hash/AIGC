import { z } from 'zod'
export const provider = z.enum(['mock', 'trellis', 'tripo', 'gateway'])
export type Provider = z.infer<typeof provider>
export const health = z.object({
  max_mb: z.number(),
  mode: provider,
  status: z.literal('ok'),
  trellis: z.boolean(),
  tripo: z.boolean(),
  gateway: z.boolean(),
  region: z.string(),
})
const report = z.object({
  iou: z.number(),
  ssim: z.number(),
  lpips: z.number(),
  physics: z.enum(['mock_pass', 'mock_fail']),
})
export const run = z.object({
  id: z.string().regex(/^(demo|[0-9a-f]{32})$/),
  name: z.string(),
  created: z.string(),
  mode: provider,
  task_id: z.string().nullable().optional(),
  generation: z
    .record(z.string(), z.union([z.string(), z.number()]))
    .nullable()
    .optional(),
  reason: z.string(),
  status: z.enum(['passed', 'limit', 'stalled', 'manual', 'failed', 'running', 'generated']),
  review: z.literal('pending'),
  thresholds: z.object({ iou: z.number(), ssim: z.number(), lpips: z.number() }).partial(),
  analysis: z
    .object({
      subject: z.string(),
      viewpoint: z.string(),
      occlusions: z.array(z.string()),
      proportions: z.string(),
      unseen_hypotheses: z.array(z.object({ part: z.string(), evidence: z.string() })),
    })
    .nullable(),
  rounds: z.array(
    z.object({
      iteration: z.number().int(),
      passed: z.boolean().nullable(),
      revision_action: z.string().nullable(),
      model_path: z.string().regex(/^iter_\d+\/model\.glb$/),
      compare_report: report.nullable(),
    }),
  ),
})
export type Run = z.infer<typeof run>
export async function request<T>(
  url: string,
  schema: z.ZodType<T>,
  body?: FormData,
  cloud?: 'gateway' | 'tripo',
): Promise<T> {
  const res = await fetch('/api/' + url, {
    method: body ? 'POST' : 'GET',
    body,
    headers: cloud ? { 'X-Forma-Cloud': 'confirm-' + cloud } : undefined,
    signal: AbortSignal.timeout(45000),
  })
  if (!res.ok) {
    const info = await res.json().catch(() => null)
    throw new Error(typeof info?.detail === 'string' ? info.detail : '请求失败，请检查本地服务')
  }
  return schema.parse(await res.json())
}
