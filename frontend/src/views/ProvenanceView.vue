<template>
  <section class="page provenance-page">
    <header class="page-head">
      <div>
        <h2>观测引用溯源工作台</h2>
        <p class="page-desc">
          旧版来源描述已迁移为可回查的观测引用：旧报告原结论原样保留，确认来源的项目按同次观测继续复算；
          迟到订正走独立审核，批准前不得使用。
        </p>
      </div>
      <div class="entry-switch" :class="{ rolled: !entryEnabled }">
        <span class="entry-state">{{ entryStateText }}</span>
        <label class="switch-row">
          办理人
          <input v-model="entryOperator" data-testid="entry-operator" placeholder="如：负责人张凤龙" />
        </label>
        <button
          class="btn"
          data-testid="toggle-entry"
          type="button"
          :disabled="!entryOperator.trim()"
          @click="toggleEntry"
        >
          {{ entryEnabled ? '回滚为旧入口（打开旧字段）' : '恢复新入口' }}
        </button>
      </div>
    </header>

    <p v-if="message" class="notice" :class="messageKind" data-testid="notice">{{ message }}</p>

    <!-- 场景固定事实 -->
    <div v-if="facts" class="fact-strip">
      <article class="fact-card">
        <span class="fact-label">甲可核原观察</span>
        <strong>{{ facts.original_observation.value }} 只</strong>
        <small>观测 #{{ facts.original_observation.observation_id }}（{{ facts.night_date }}）</small>
      </article>
      <article class="fact-card">
        <span class="fact-label">同夜已核更正（已批准）</span>
        <strong>{{ facts.approved_correction.value }} 只</strong>
        <small>{{ facts.approved_correction.confirmation_no }} · {{ facts.approved_correction.status }}</small>
      </article>
      <article class="fact-card" :class="{ blocked: facts.late_correction.status !== '已批准' }">
        <span class="fact-label">迟到更正（批准前禁用）</span>
        <strong>{{ facts.late_correction.value }} 只</strong>
        <small>{{ facts.late_correction.confirmation_no }} · {{ facts.late_correction.status }}</small>
      </article>
      <article class="fact-card">
        <span class="fact-label">前夜已核基线</span>
        <strong>{{ facts.baseline_value }} 只</strong>
        <small>原口径应少 {{ Math.abs(facts.expected.original_basis_delta) }} / 更正口径应多 {{ facts.expected.correction_basis_delta }}</small>
      </article>
    </div>

    <div v-if="entryEvents.length" class="audit-events">
      <span class="audit-title">入口切换留痕：</span>
      <span v-for="(ev, i) in entryEvents" :key="i" class="audit-item">
        {{ ev.event }}（办理人：{{ ev.operator }}，前态：{{ ev.previous }}）
      </span>
    </div>

    <div class="work-grid">
      <!-- 左栏：行为观测原记录详情 + 订正审核 -->
      <section class="panel">
        <h3>行为观测原记录详情（订正从这里发起）</h3>
        <label class="select-row">
          选择观测
          <select v-model.number="selectedObservationId" data-testid="observation-select" @change="loadObservation">
            <option v-for="obs in observations" :key="Number(obs.id)" :value="Number(obs.id)">
              #{{ obs.id }} {{ obs['观测对象'] }}（{{ obs['观测日期'] }}）
            </option>
          </select>
        </label>

        <div v-if="selectedObservation" class="obs-detail" data-testid="obs-detail">
          <dl class="obs-grid">
            <div><dt>观测对象</dt><dd>{{ selectedObservation['观测对象'] }}</dd></div>
            <div><dt>行为类型</dt><dd>{{ selectedObservation['行为类型'] }}</dd></div>
            <div><dt>起止时间</dt><dd>{{ selectedObservation['起止时间'] }}</dd></div>
            <div><dt>参与个体数（原值）</dt><dd class="original-value">{{ selectedObservation['参与个体数'] }} 只</dd></div>
            <div><dt>观测人</dt><dd>{{ selectedObservation['观测人'] }}</dd></div>
            <div><dt>状态</dt><dd>{{ selectedObservation['status'] }}</dd></div>
          </dl>
          <p class="hint">订正只挂在本观测下，不新增独立观测记录，避免被误算成另一个独立来源；原观测值始终不改写。</p>

          <h4>迟到订正请求</h4>
          <form class="inline-form" @submit.prevent="onSubmitCorrection">
            <label>订正字段
              <select v-model="correctionForm.field_name">
                <option>参与个体数</option>
                <option>环境条件</option>
              </select>
            </label>
            <label>新值
              <input v-model="correctionForm.new_value" data-testid="correction-new-value" placeholder="如 21" required />
            </label>
            <label>订正理由
              <input v-model="correctionForm.reason" placeholder="迟到订正原因" required />
            </label>
            <label>请求人（观测员）
              <input v-model="correctionForm.requester" data-testid="correction-requester" placeholder="如 陈小东" required />
            </label>
            <button class="btn primary" data-testid="submit-correction" type="submit">提交迟到订正（只保存待审）</button>
          </form>

          <h4>订正记录与独立审核（原值 / 新值可对照）</h4>
          <table class="data-table correction-table">
            <thead>
              <tr><th>确认号</th><th>字段</th><th>原值</th><th>新值</th><th>状态</th><th>请求人</th><th>审核员</th><th>办理</th></tr>
            </thead>
            <tbody>
              <tr v-for="corr in observationCorrections" :key="corr.confirmation_no"
                  :data-testid="`correction-row-${corr.confirmation_no}`">
                <td>{{ corr.confirmation_no }}</td>
                <td>{{ corr.field_name }}</td>
                <td class="original-value">{{ corr.original_value }}</td>
                <td class="new-value">{{ corr.new_value }}</td>
                <td><span class="status-pill" :class="corrStatusClass(corr.status)">{{ corr.status }}</span></td>
                <td>{{ corr.requester }}</td>
                <td>{{ corr.reviewer || '—' }}</td>
                <td>
                  <template v-if="corr.status === '待审核'">
                    <input v-model="reviewDraft[corr.confirmation_no]" :data-testid="`reviewer-${corr.confirmation_no}`"
                           placeholder="另一位审核员" class="reviewer-input" />
                    <button class="link" type="button"
                            :data-testid="`approve-${corr.confirmation_no}`"
                            @click="onReview(corr.confirmation_no, true)">批准</button>
                    <button class="link warn" type="button"
                            @click="onReview(corr.confirmation_no, false)">退回</button>
                  </template>
                  <span v-else class="muted">{{ corr.reviewed_at }}</span>
                </td>
              </tr>
              <tr v-if="!observationCorrections.length">
                <td colspan="8" class="empty-state">该观测暂无订正记录</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 右栏：数据分析比较与复算 -->
      <section class="panel">
        <h3>数据分析：同夜观测版本复算</h3>
        <label class="select-row">
          选择分析（同主题两份旧报告）
          <select v-model.number="selectedAnalysisId" data-testid="analysis-select" @change="loadComparison">
            <option v-for="a in analyses" :key="Number(a.id)" :value="Number(a.id)">
              #{{ a.id }} {{ a['分析主题'] }}
            </option>
          </select>
        </label>

        <div v-if="comparison" class="comparison" data-testid="comparison">
          <div class="legacy-box">
            <div><span class="box-label">旧版来源文本（回滚可打开）：</span>{{ comparison.legacy_source_text }}</div>
            <div class="locked-conclusion">
              <span class="box-label">已对外原结论（锁定，不可覆盖）：</span>{{ comparison.published_conclusion }}
            </div>
          </div>

          <h4>迁移后的可回查来源</h4>
          <ul class="ref-list">
            <li v-for="ref in comparison.source_references" :key="ref.ref_key"
                class="ref-item" :class="{ untraceable: !ref.traceable }"
                :data-testid="`ref-${ref.ref_key}`">
              <div>
                <strong>{{ ref.ref_key }}</strong>
                <span class="pill" :class="ref.traceable ? 'pill-ok' : 'pill-block'">
                  {{ ref.traceable ? '可回查' : '出处未明' }}
                </span>
                <span v-if="ref.adopted" class="pill pill-done">已一起采用</span>
                <span v-else class="pill pill-todo">{{ ref.pending_reason || '还需要处理' }}</span>
              </div>
              <p class="ref-note">{{ ref.note }}</p>
              <p v-if="ref.raw_material" class="ref-note muted">原材料：{{ ref.raw_material }}</p>
              <p v-else class="ref-note muted">
                绑定观测：behavior_observe#{{ ref.observation_id }}
                <button class="link" type="button" @click="jumpToObservation(Number(ref.observation_id))">打开原观测</button>
              </p>
            </li>
          </ul>

          <h4>可采用的同夜观测版本（审核员可见采用状态）</h4>
          <table class="data-table">
            <thead><tr><th>订正确认号</th><th>原值→新值</th><th>状态</th><th>可用性 / 采用情况</th></tr></thead>
            <tbody>
              <tr v-for="corr in comparison.available_corrections" :key="corr.confirmation_no">
                <td>{{ corr.confirmation_no }}</td>
                <td>{{ corr.original_value }} → {{ corr.new_value }}</td>
                <td><span class="status-pill" :class="corrStatusClass(corr.status)">{{ corr.status }}</span></td>
                <td>
                  <span v-if="corr.adopted" class="pill pill-done">已采用</span>
                  <span v-else class="pill" :class="corr.usable ? 'pill-ok' : 'pill-block'">{{ corr.pending_reason }}</span>
                </td>
              </tr>
              <tr v-if="!comparison.available_corrections.length">
                <td colspan="4" class="empty-state">暂无可订正版本</td>
              </tr>
            </tbody>
          </table>

          <h4>登记新一轮复算</h4>
          <form class="inline-form recalc-form" @submit.prevent="onSubmitRecalc">
            <label>入口（由当前开关决定）
              <input :value="comparison.entry_status.active_entry" disabled />
            </label>
            <label>采用口径
              <select v-model="recalcForm.basis" data-testid="recalc-basis">
                <option value="original">原观测（原口径）</option>
                <option value="correction"
                        :disabled="!comparison.allowed_basis.includes('correction')">
                  已批准订正（更正口径）
                </option>
              </select>
            </label>
            <label v-if="recalcForm.basis === 'correction'">订正确认号
              <select v-model="recalcForm.correction_confirmation_no" data-testid="recalc-correction-no">
                <option value="" disabled>请选择已获准确认号</option>
                <option v-for="corr in usableCorrections" :key="corr.confirmation_no" :value="corr.confirmation_no">
                  {{ corr.confirmation_no }}（{{ corr.new_value }} 只）
                </option>
              </select>
            </label>
            <label>绑定观测
              <select v-model.number="recalcForm.observation_id" data-testid="recalc-observation">
                <option v-for="ref in traceableRefs" :key="ref.ref_key" :value="Number(ref.observation_id)">
                  behavior_observe#{{ ref.observation_id }}
                </option>
              </select>
            </label>
            <label>办理人
              <input v-model="recalcForm.operator" data-testid="recalc-operator" placeholder="如 王国栋" required />
            </label>
            <label>采用说明
              <input v-model="recalcForm.adoption_note" placeholder="该次采用说明（可选）" />
            </label>
            <button class="btn primary" data-testid="submit-recalc" type="submit">登记复算确认</button>
          </form>
          <p v-if="!traceableRefs.length" class="notice error">
            来源不可核：只能回看原材料与出处未明说明，不能用当前观测冒充历史输入，因此无法登记复算。
          </p>

          <h4>复算历史（结果凭据指明实际采用版本）</h4>
          <table class="data-table recalc-table">
            <thead>
              <tr><th>确认号</th><th>入口</th><th>口径</th><th>采用值</th><th>对基线</th><th>办理人</th><th>状态</th><th>结果凭据</th></tr>
            </thead>
            <tbody>
              <tr v-for="rc in comparison.recalculations" :key="rc.confirmation_no"
                  :data-testid="`recalc-row-${rc.confirmation_no}`"
                  :class="{ 'rolled-row': rc.rolled_back }">
                <td>{{ rc.confirmation_no }}</td>
                <td>{{ rc.entry }}<span v-if="rc.rolled_back" class="pill pill-todo">回滚期</span></td>
                <td>{{ rc.basis_label }}<small v-if="rc.correction_confirmation_no">（{{ rc.correction_confirmation_no }}）</small></td>
                <td>{{ rc.adopted_value }} 只</td>
                <td :class="rc.delta < 0 ? 'delta-down' : rc.delta > 0 ? 'delta-up' : ''">
                  {{ rc.delta > 0 ? '+' : '' }}{{ rc.delta }}
                </td>
                <td>{{ rc.operator }}</td>
                <td>{{ rc.status }}</td>
                <td class="credential">{{ rc.result_credential }}</td>
              </tr>
              <tr v-if="!comparison.recalculations.length">
                <td colspan="8" class="empty-state">暂无复算记录</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  getComparison,
  getEntryStatus,
  getObservations,
  getScenarioFacts,
  listAnalyses,
  registerRecalculation,
  reviewCorrection,
  setEntryStatus,
  submitCorrection,
} from '@/api/provenance'
import type {
  Comparison,
  Correction,
  EntryStatus,
  Recalculation,
  ScenarioFacts,
} from '@/api/provenance'

type AnyRow = Record<string, string | number | boolean>

function nowText(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const entryEnabled = ref(true)
const entryOperator = ref('张凤龙')
const entryEvents = ref<EntryStatus['events']>([])
const entryStateText = computed(() =>
  entryEnabled.value ? '当前：新入口（观测引用复算）' : '当前：旧入口（回滚中，旧字段已打开）',
)
const facts = ref<ScenarioFacts | null>(null)
const observations = ref<AnyRow[]>([])
const analyses = ref<AnyRow[]>([])
const selectedObservationId = ref<number | null>(null)
const selectedObservation = ref<AnyRow | null>(null)
const selectedAnalysisId = ref<number | null>(null)
const comparison = ref<Comparison | null>(null)
const message = ref('')
const messageKind = ref<'ok' | 'error'>('ok')
const reviewDraft = reactive<Record<string, string>>({})

const correctionForm = reactive({
  field_name: '参与个体数',
  new_value: '',
  reason: '',
  requester: '陈小东',
})
const recalcForm = reactive({
  basis: 'original' as 'original' | 'correction',
  correction_confirmation_no: '',
  observation_id: null as number | null,
  operator: '王国栋',
  adoption_note: '',
})

const observationCorrections = computed<Correction[]>(() => {
  const raw = (selectedObservation.value?.corrections as Correction[] | undefined) ?? []
  return [...raw].sort((a, b) => a.confirmation_no.localeCompare(b.confirmation_no))
})

const traceableRefs = computed(() =>
  (comparison.value?.source_references ?? []).filter((ref) => ref.traceable),
)
const usableCorrections = computed(() =>
  (comparison.value?.available_corrections ?? []).filter((corr) => corr.usable),
)

function notify(text: string, kind: 'ok' | 'error' = 'ok') {
  message.value = text
  messageKind.value = kind
}

function corrStatusClass(status: string): string {
  if (status === '已批准') return 'st-ok'
  if (status === '待审核') return 'st-pending'
  return 'st-block'
}

async function loadEntryStatus() {
  const res = await getEntryStatus()
  if (res.ok && res.data) {
    entryEnabled.value = res.data.new_entry_enabled
    entryEvents.value = res.data.events
  }
}

async function toggleEntry() {
  const target = !entryEnabled.value
  const res = await setEntryStatus(target, entryOperator.value.trim())
  if (!res.ok || !res.data) {
    notify(res.message, 'error')
    return
  }
  entryEnabled.value = res.data.new_entry_enabled
  entryEvents.value = res.data.events
  notify(`已切换为：${res.data.active_entry}`)
  if (comparison.value) await loadComparison()
}

async function loadObservation() {
  if (selectedObservationId.value === null) return
  const res = await getObservations()
  if (res.ok && res.data) {
    observations.value = res.data as AnyRow[]
    selectedObservation.value =
      observations.value.find((row) => Number(row.id) === selectedObservationId.value) ?? null
  }
}

async function onSubmitCorrection() {
  if (selectedObservationId.value === null) return
  const res = await submitCorrection(selectedObservationId.value, {
    field_name: correctionForm.field_name,
    new_value: correctionForm.new_value,
    reason: correctionForm.reason,
    requester: correctionForm.requester,
    requested_at: nowText(),
  })
  if (!res.ok) {
    notify(res.message, 'error')
    return
  }
  notify(`订正请求 ${res.data?.confirmation_no} 已保存为待审核，等待另一位审核员独立审核`)
  correctionForm.new_value = ''
  correctionForm.reason = ''
  await loadObservation()
  if (comparison.value) await loadComparison()
}

async function onReview(confirmationNo: string, approved: boolean) {
  const reviewer = (reviewDraft[confirmationNo] || '').trim()
  if (!reviewer) {
    notify('请填写办理该条订正的审核员（须与请求人不同）', 'error')
    return
  }
  const res = await reviewCorrection(confirmationNo, {
    reviewer,
    reviewed_at: nowText(),
    approved,
  })
  if (!res.ok) {
    notify(res.message, 'error')
    return
  }
  notify(`订正确认号 ${confirmationNo} 已${approved ? '批准' : '退回'}，原值/新值可回查`)
  reviewDraft[confirmationNo] = ''
  await loadObservation()
  if (comparison.value) await loadComparison()
  const factsRes = await getScenarioFacts()
  if (factsRes.ok && factsRes.data) facts.value = factsRes.data
}

async function loadComparison() {
  if (selectedAnalysisId.value === null) {
    comparison.value = null
    return
  }
  const res = await getComparison(selectedAnalysisId.value)
  if (!res.ok || !res.data) {
    notify(res.message, 'error')
    comparison.value = null
    return
  }
  comparison.value = res.data
  const firstTraceable = res.data.source_references.find((ref) => ref.traceable)
  recalcForm.observation_id = firstTraceable ? Number(firstTraceable.observation_id) : null
  recalcForm.basis = 'original'
  recalcForm.correction_confirmation_no = ''
}

async function onSubmitRecalc() {
  if (selectedAnalysisId.value === null) return
  const res = await registerRecalculation(selectedAnalysisId.value, {
    entry: entryEnabled.value ? 'new' : 'legacy',
    basis: recalcForm.basis,
    observation_id: recalcForm.observation_id,
    correction_confirmation_no: recalcForm.correction_confirmation_no,
    operator: recalcForm.operator,
    submitted_at: nowText(),
    adoption_note: recalcForm.adoption_note,
  })
  if (!res.ok || !res.data) {
    notify(res.message, 'error')
    return
  }
  const rc = res.data as Recalculation
  notify(`复算确认 ${rc.confirmation_no} 已登记：${rc.result_credential}`)
  recalcForm.adoption_note = ''
  recalcForm.correction_confirmation_no = ''
  await loadComparison()
}

function jumpToObservation(observationId: number) {
  selectedObservationId.value = observationId
  void loadObservation()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

onMounted(async () => {
  const [statusRes, factsRes, obsRes, analysesRes] = await Promise.all([
    getEntryStatus(),
    getScenarioFacts(),
    getObservations(),
    listAnalyses(),
  ])
  if (statusRes.ok && statusRes.data) {
    entryEnabled.value = statusRes.data.new_entry_enabled
    entryEvents.value = statusRes.data.events
  }
  if (factsRes.ok && factsRes.data) facts.value = factsRes.data
  if (obsRes.ok && obsRes.data) observations.value = obsRes.data as AnyRow[]
  if (analysesRes.ok && analysesRes.data) analyses.value = analysesRes.data as AnyRow[]
  const nightObs = observations.value.find((row) => Number(row.id) === 8)
  selectedObservationId.value = nightObs ? 8 : (Number(observations.value[0]?.id) || null)
  selectedAnalysisId.value = 7
  await Promise.all([loadObservation(), loadComparison()])
})
</script>

<style scoped>
.provenance-page { display: block; }
.entry-switch {
  display: flex; align-items: center; gap: 10px;
  background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px;
}
.entry-switch.rolled { border-color: #b45309; background: #fffbeb; }
.entry-state { font-weight: 600; font-size: 13px; white-space: nowrap; }
.switch-row { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }
.switch-row input { border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; width: 13em; }
.notice { padding: 8px 12px; border-radius: 6px; font-size: 13px; margin: 8px 0; }
.notice.ok { background: #ecfdf5; color: #065f46; border: 1px solid #a7f3d0; }
.notice.error { background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }
.fact-strip { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 12px 0; }
.fact-card { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px; display: flex; flex-direction: column; gap: 4px; }
.fact-card.blocked { border-color: #f59e0b; background: #fffbeb; }
.fact-label { color: var(--muted); font-size: 12px; }
.fact-card strong { font-size: 22px; }
.fact-card small { color: var(--muted); font-size: 11px; }
.audit-events { font-size: 12px; color: var(--muted); margin-bottom: 12px; display: flex; flex-wrap: wrap; gap: 8px; }
.audit-title { font-weight: 600; }
.audit-item { background: #f1f5f9; border-radius: 4px; padding: 2px 8px; }
.work-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }
.panel { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
.panel h3 { margin: 0 0 12px; font-size: 15px; }
.panel h4 { margin: 16px 0 8px; font-size: 13px; }
.select-row { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); margin-bottom: 10px; }
.select-row select { flex: 1; border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; }
.obs-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 16px; margin: 0; }
.obs-grid dt { color: var(--muted); font-size: 11px; }
.obs-grid dd { margin: 2px 0 0; font-size: 13px; }
.original-value { color: #1d4ed8; font-weight: 600; }
.new-value { color: #b45309; font-weight: 600; }
.hint { font-size: 12px; color: var(--muted); background: #f8fafc; border-radius: 6px; padding: 6px 8px; }
.inline-form { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.inline-form label { display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--muted); }
.inline-form input, .inline-form select { border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; font-size: 13px; }
.inline-form button { grid-column: 1 / -1; }
.correction-table, .recalc-table { font-size: 12px; }
.reviewer-input { width: 7em; border: 1px solid var(--border); border-radius: 4px; padding: 3px 6px; }
.link.warn { color: #b42318; }
.muted { color: var(--muted); }
.status-pill { padding: 2px 8px; border-radius: 10px; font-size: 11px; }
.st-ok { background: #dcfce7; color: #166534; }
.st-pending { background: #fef3c7; color: #92400e; }
.st-block { background: #fee2e2; color: #991b1b; }
.legacy-box { background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font-size: 12px; display: flex; flex-direction: column; gap: 8px; }
.box-label { color: var(--muted); }
.locked-conclusion { color: #065f46; }
.ref-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
.ref-item { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 12px; }
.ref-item.untraceable { border-color: #f59e0b; background: #fffbeb; }
.ref-note { margin: 4px 0 0; color: var(--muted); }
.pill { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 11px; margin-left: 6px; }
.pill-ok { background: #dcfce7; color: #166534; }
.pill-block { background: #fee2e2; color: #991b1b; }
.pill-done { background: #dbeafe; color: #1e40af; }
.pill-todo { background: #fef3c7; color: #92400e; }
.recalc-form { margin-bottom: 8px; }
.rolled-row { background: #fffbeb; }
.delta-down { color: #b45309; font-weight: 600; }
.delta-up { color: #166534; font-weight: 600; }
.credential { font-size: 11px; color: #334155; max-width: 22em; }
@media (max-width: 1100px) {
  .work-grid, .fact-strip { grid-template-columns: 1fr; }
}
</style>
