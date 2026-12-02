/** 观测引用溯源接口：迟到订正、独立审核、复算登记、入口回滚。 */
import { request } from './client'

export type EntryStatus = {
  new_entry_enabled: boolean
  active_entry: string
  events: { event: string; operator: string; previous: string }[]
}

export type Correction = {
  confirmation_no: string
  observation_id: number
  field_name: string
  original_value: string
  new_value: string
  reason: string
  requester: string
  requested_at: string
  reviewer: string
  reviewed_at: string
  review_note?: string
  status: '待审核' | '已批准' | '已退回'
  observation?: { id: number; 观测对象?: string; 观测日期?: string; 参与个体数?: string }
  usable?: boolean
  adopted?: boolean
  pending_reason?: string
}

export type SourceReference = {
  ref_key: string
  module: string
  observation_id: number | null
  traceable: boolean
  legacy_text: string
  raw_material?: string
  note: string
  migrated_at: string
  adopted: boolean
  adopted_confirmations?: string[]
  pending_reason: string
}

export type Recalculation = {
  confirmation_no: string
  round_no: number
  entry: string
  basis: 'original' | 'correction'
  basis_label: string
  observation_id: number
  correction_confirmation_no: string
  adopted_value: number
  baseline_value: number
  delta: number
  operator: string
  submitted_at: string
  status: string
  result_credential: string
  adoption_note: string
  rolled_back: boolean
}

export type Comparison = {
  analysis_id: number
  analysis_topic: string
  published_conclusion: string
  published_conclusion_locked: boolean
  legacy_source_text: string
  allowed_basis: ('original' | 'correction')[]
  allowed_basis_labels: string[]
  draft: { round_no: number; baseline_value: number }
  entry_status: { new_entry_enabled: boolean; active_entry: string }
  source_references: SourceReference[]
  available_corrections: Correction[]
  recalculations: Recalculation[]
}

export type ScenarioFacts = {
  night_date: string
  original_observation: { observation_id: number; value: number }
  approved_correction: { confirmation_no: string; value: number; status: string }
  late_correction: { confirmation_no: string; value: number; status: string }
  baseline_value: number
  expected: { original_basis_delta: number; correction_basis_delta: number }
}

export type ApiResult<T> = { ok: boolean; message: string; data: T | null }

async function call<T>(path: string, init?: RequestInit): Promise<ApiResult<T>> {
  const response = await request(path, init)
  return (await response.json()) as ApiResult<T>
}

export async function getEntryStatus(): Promise<ApiResult<EntryStatus>> {
  return call('/api/provenance/entry-status')
}

export async function setEntryStatus(
  newEntryEnabled: boolean,
  operator: string,
): Promise<ApiResult<EntryStatus>> {
  return call('/api/provenance/entry-status', {
    method: 'PUT',
    body: JSON.stringify({ new_entry_enabled: newEntryEnabled, operator }),
  })
}

export async function getScenarioFacts(): Promise<ApiResult<ScenarioFacts>> {
  return call('/api/provenance/scenario-facts')
}

export async function getObservations(): Promise<ApiResult<Record<string, unknown>[]>> {
  return call('/api/provenance/observations')
}

export async function getObservation(
  observationId: number,
): Promise<ApiResult<Record<string, unknown>>> {
  return call(`/api/provenance/observations/${observationId}`)
}

export async function listCorrections(
  status?: string,
): Promise<ApiResult<Correction[]>> {
  const query = status ? `?status=${encodeURIComponent(status)}` : ''
  return call(`/api/provenance/corrections${query}`)
}

export async function submitCorrection(
  observationId: number,
  payload: {
    field_name: string
    new_value: string
    reason: string
    requester: string
    requested_at: string
  },
): Promise<ApiResult<Correction>> {
  return call(`/api/provenance/observations/${observationId}/corrections`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function reviewCorrection(
  confirmationNo: string,
  payload: { reviewer: string; reviewed_at: string; approved: boolean; review_note?: string },
): Promise<ApiResult<Correction>> {
  return call(`/api/provenance/corrections/${confirmationNo}/review`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function listAnalyses(): Promise<ApiResult<Record<string, unknown>[]>> {
  return call('/api/provenance/analyses')
}

export async function getComparison(analysisId: number): Promise<ApiResult<Comparison>> {
  return call(`/api/provenance/analyses/${analysisId}/comparison`)
}

export async function registerRecalculation(
  analysisId: number,
  payload: {
    entry: 'legacy' | 'new'
    basis: 'original' | 'correction'
    observation_id: number | null
    correction_confirmation_no?: string
    operator: string
    submitted_at: string
    adoption_note?: string
  },
): Promise<ApiResult<Recalculation>> {
  return call(`/api/provenance/analyses/${analysisId}/recalculations`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}
