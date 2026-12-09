import { Alert, Button, Checkbox, Collapse, ConfigProvider, Input, Steps } from 'antd'
import type { FormEvent } from 'react'
import {
  ArrowRight,
  CalendarDays,
  FlaskConical,
  Compass,
  Hotel,
  MapPin,
  Plane,
  Plus,
  Route,
  ShieldCheck,
  Sparkles,
  Ticket,
  Trash2,
  Users,
  Wallet,
} from 'lucide-react'
import { dateAt, shortDate, yuan } from './api'
import { FormSelect, textOptions, type SelectOption } from './forms/FormSelect'
import { demoDraft } from './trips/demoDraft'
import type { Draft, DraftBooking, Intake, Options, Slot } from './types'

const agentRoles = [
  { name: '需求 Agent', icon: Compass, colors: 'bg-accent-soft text-accent' },
  { name: '出行、住宿、游玩 Agent', icon: Plane, colors: 'bg-[#eaf1fb] text-[#365785]' },
  { name: '行程 Agent', icon: Route, colors: 'bg-[#f2ead8] text-[#8a633a]' },
  { name: '检查 Agent', icon: ShieldCheck, colors: 'bg-accent-soft text-accent' },
]
const interests = ['自然风光', '历史人文', '地道美食', '博物馆', '茶文化', '休闲漫步']
const demoOrigins = ['北京', '上海', '广州', '深圳', '成都']
const bookingKinds: SelectOption<Slot>[] = [
  { value: 'outbound', label: '去程班次' },
  { value: 'return', label: '返程班次' },
  { value: 'stay', label: '酒店' },
  { value: 'activity', label: '活动' },
]
const transportModes: SelectOption<NonNullable<DraftBooking['mode']>>[] = [
  { value: 'flight', label: '航班' },
  { value: 'train', label: '高铁' },
]

const emptyBooking: DraftBooking = {
  slot: 'outbound',
  name: '',
  paid_minor: null,
  start: '',
  end: '',
  mode: 'flight',
  location_id: null,
}

function BookingFields({
  item,
  index,
  options,
  onChange,
  onDelete,
  disabled,
  error,
}: {
  item: DraftBooking
  index: number
  options: Options | null
  onChange: (item: DraftBooking) => void
  onDelete: () => void
  disabled: boolean
  error?: string
}) {
  const hotel = item.slot === 'stay'
  const vehicle = item.slot === 'outbound' || item.slot === 'return'
  const update = <K extends keyof DraftBooking>(key: K, value: DraftBooking[K]) =>
    onChange({ ...item, [key]: value })
  return (
    <div className="booking-fields">
      <div className="section-line">
        <strong>已订项目 {index + 1}</strong>
        <Button
          type="text"
          size="small"
          onClick={onDelete}
          aria-label={`移除已订项目 ${index + 1}`}
        >
          <Trash2 size={17} />
        </Button>
      </div>
      <div className="form-grid grid-cols-2">
        <FormSelect<Slot>
          label="类别"
          value={item.slot}
          options={bookingKinds}
          disabled={disabled}
          onChange={(slot) => slot && onChange({ ...emptyBooking, slot })}
        />
        <label>
          名称
          <Input
            required
            placeholder="班次、酒店或活动名称"
            value={item.name}
            maxLength={100}
            onChange={(event) => update('name', event.target.value)}
          />
        </label>
        <label>
          {hotel ? '入住日期' : '开始时间（北京时间）'}
          <Input
            required
            type={hotel ? 'date' : 'datetime-local'}
            value={item.start}
            onChange={(event) => update('start', event.target.value)}
          />
        </label>
        <label>
          {hotel ? '退房日期' : '结束时间（北京时间）'}
          <Input
            required
            type={hotel ? 'date' : 'datetime-local'}
            value={item.end}
            onChange={(event) => update('end', event.target.value)}
          />
        </label>
        {vehicle ? (
          <FormSelect
            label="交通方式"
            value={item.mode}
            options={transportModes}
            disabled={disabled}
            onChange={(mode) => update('mode', mode)}
          />
        ) : (
          <FormSelect
            label="附近地标"
            value={item.location_id}
            options={(options?.places ?? []).map((place) => ({
              value: place.id,
              label: place.name,
            }))}
            placeholder="选择路线计算参考点"
            disabled={disabled}
            searchable
            required
            onChange={(location) => update('location_id', location)}
          />
        )}
        <label>
          已付总额（元）
          <Input
            type="number"
            placeholder="选填，留空待确认"
            min="0"
            step="0.01"
            value={item.paid_minor === null ? '' : item.paid_minor / 100}
            onChange={(event) =>
              update(
                'paid_minor',
                event.target.value ? Math.round(Number(event.target.value) * 100) : null,
              )
            }
          />
        </label>
      </div>
      {error && <p className="error-text">{error}</p>}
    </div>
  )
}

export default function TripForm({
  draft,
  options,
  intake,
  busy,
  error,
  onChange,
  onReview,
  onGenerate,
}: {
  draft: Draft
  options: Options | null
  intake: Intake | null
  busy: string
  error: string
  onChange: (draft: Draft) => void
  onReview: () => void
  onGenerate: () => void
}) {
  const update = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    onChange({ ...draft, [key]: value })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    onReview()
  }
  const requirements = intake?.requirements
  const questions = intake?.questions ?? {}

  return (
    <>
      <div className="panel px-4 py-3" role="group" aria-label="行程创建进度">
        <Steps
          current={requirements ? 1 : 0}
          size="small"
          responsive={false}
          titlePlacement="vertical"
          items={['填写需求', '确认约束', '生成行程'].map((title) => ({ title }))}
        />
      </div>

      <div className="setup-layout" id="requirements">
        <ConfigProvider componentDisabled={!!busy}>
          <form className="panel trip-form" onSubmit={submit}>
            <div className="section-line form-title">
              <h2>旅行需求</h2>
              <div className="section-icon">
                <Compass size={19} />
              </div>
            </div>
            <fieldset disabled={!!busy}>
              <div className="form-grid grid-cols-2">
                <FormSelect
                  label={
                    <>
                      <Plane size={15} /> 出发地
                    </>
                  }
                  value={draft.origin || null}
                  options={textOptions(options?.origins ?? demoOrigins)}
                  placeholder="请选择出发地"
                  error={questions.origin}
                  disabled={!!busy}
                  searchable
                  clearable
                  required
                  onChange={(origin) => update('origin', origin ?? '')}
                />
                <FormSelect
                  label={
                    <>
                      <MapPin size={15} /> 目的地
                    </>
                  }
                  value={draft.destination || null}
                  options={textOptions(options?.destinations ?? ['杭州'])}
                  placeholder="请选择目的地"
                  error={questions.destination}
                  disabled={!!busy}
                  required
                  onChange={(destination) => update('destination', destination ?? '')}
                />
              </div>
              <div className="form-grid form-grid--dates">
                <label>
                  <CalendarDays size={15} /> 出发日期
                  <Input
                    type="date"
                    min={dateAt()}
                    value={draft.start_date}
                    onChange={(event) => update('start_date', event.target.value)}
                  />
                  {questions.start_date && (
                    <span className="error-text">{questions.start_date}</span>
                  )}
                </label>
                <label>
                  <CalendarDays size={15} /> 返程日期
                  <Input
                    type="date"
                    min={draft.start_date || dateAt()}
                    value={draft.end_date}
                    onChange={(event) => update('end_date', event.target.value)}
                  />
                  {questions.end_date && <span className="error-text">{questions.end_date}</span>}
                </label>
                <label>
                  <Users size={15} /> 人数
                  <Input
                    type="number"
                    min="1"
                    max="20"
                    value={draft.travelers ?? ''}
                    onChange={(event) => update('travelers', Number(event.target.value) || null)}
                  />
                  {questions.travelers && <span className="error-text">{questions.travelers}</span>}
                </label>
                <label>
                  <Wallet size={15} /> 总预算（元）
                  <Input
                    type="number"
                    min="1"
                    max="1000000"
                    value={draft.budget_yuan ?? ''}
                    onChange={(event) => update('budget_yuan', Number(event.target.value) || null)}
                  />
                  {questions.budget_yuan && (
                    <span className="error-text">{questions.budget_yuan}</span>
                  )}
                </label>
              </div>

              <div className="my-[21px]">
                <div className="field-title">
                  <Sparkles size={15} /> 兴趣偏好
                </div>
                <Checkbox.Group
                  className="mt-2.5"
                  aria-label="兴趣偏好"
                  options={options?.interests ?? interests}
                  value={draft.interests}
                  onChange={(values) => update('interests', values)}
                />
              </div>
              <Collapse
                size="small"
                destroyOnHidden
                collapsible={busy ? 'disabled' : undefined}
                items={[
                  {
                    key: 'hotel',
                    label: (
                      <span className="inline-flex items-center gap-1.5">
                        <Hotel size={16} /> 住宿条件
                      </span>
                    ),
                    children: (
                      <div className="form-grid grid-cols-2">
                        <FormSelect
                          label="限定区域"
                          value={draft.hotel_area}
                          options={textOptions(['湖滨', '武林', '清河坊', '西湖西线', '城东'])}
                          placeholder="不限"
                          disabled={!!busy}
                          clearable
                          onChange={(area) => update('hotel_area', area)}
                        />
                        <FormSelect
                          label="房型"
                          value={draft.room_type}
                          options={textOptions(['双床', '大床'])}
                          placeholder="不限"
                          disabled={!!busy}
                          clearable
                          onChange={(type) => update('room_type', type)}
                        />
                        <label>
                          每晚总房费上限（元）
                          <Input
                            type="number"
                            min="1"
                            value={draft.hotel_max_night ?? ''}
                            onChange={(event) =>
                              update('hotel_max_night', Number(event.target.value) || null)
                            }
                          />
                        </label>
                        <label>
                          距湖滨直线距离上限（公里）
                          <Input
                            type="number"
                            min="0.1"
                            max="100"
                            step="0.1"
                            value={draft.hotel_max_km ?? ''}
                            onChange={(event) =>
                              update('hotel_max_km', Number(event.target.value) || null)
                            }
                          />
                        </label>
                        <Checkbox
                          checked={draft.refundable_only}
                          onChange={(event) => update('refundable_only', event.target.checked)}
                        >
                          仅显示可免费取消
                        </Checkbox>
                      </div>
                    ),
                  },
                ]}
              />
              <div className="booking-section">
                <div className="section-line">
                  <div className="field-title">
                    <Ticket size={16} /> 已预订项目{' '}
                    <span className="muted">
                      {draft.booked.length ? `${draft.booked.length} 项` : '选填'}
                    </span>
                  </div>
                  <Button
                    type="link"
                    size="small"
                    onClick={() => update('booked', [...draft.booked, { ...emptyBooking }])}
                    disabled={!!busy || draft.booked.length >= 25}
                  >
                    <Plus size={15} /> 添加
                  </Button>
                </div>
                {questions.booked && <p className="error-text">{questions.booked}</p>}
                {draft.booked.map((item, index) => (
                  <BookingFields
                    key={index}
                    item={item}
                    disabled={!!busy}
                    index={index}
                    options={options}
                    error={questions[`booked.${index}`]}
                    onChange={(updated) =>
                      update(
                        'booked',
                        draft.booked.map((value, i) => (i === index ? updated : value)),
                      )
                    }
                    onDelete={() =>
                      update(
                        'booked',
                        draft.booked.filter((_, i) => i !== index),
                      )
                    }
                  />
                ))}
              </div>
              {draft.simulate_timeout && (
                <Alert
                  className="mt-3"
                  type="warning"
                  title="已启用住宿供应商超时模拟"
                  action={
                    <Button
                      type="link"
                      size="small"
                      onClick={() => update('simulate_timeout', null)}
                    >
                      关闭
                    </Button>
                  }
                />
              )}
              {error && <Alert className="mt-3" type="error" showIcon title={error} />}
              <div className="form-actions">
                <span>杭州自由行 · 3–5 天</span>
                <Button type="primary" htmlType="submit">
                  {busy || '确认旅行约束'}
                  <ArrowRight size={17} />
                </Button>
              </div>
            </fieldset>
          </form>
        </ConfigProvider>
        <aside className="grid grid-cols-1 gap-[17px]">
          {requirements && (
            <section className="panel sidebar-panel confirmation" aria-live="polite">
              <div className="section-line">
                <h2>确认约束</h2>
                <ShieldCheck size={20} />
              </div>
              <dl className="confirmation-list">
                <div>
                  <dt>行程</dt>
                  <dd>
                    {requirements.origin} → {requirements.destination}
                  </dd>
                </div>
                <div>
                  <dt>日期</dt>
                  <dd>
                    {shortDate(requirements.start_date)}–{shortDate(requirements.end_date)}
                  </dd>
                </div>
                <div>
                  <dt>人数与总预算</dt>
                  <dd>
                    {requirements.travelers} 人 · {yuan((requirements.budget_yuan ?? 0) * 100)}
                  </dd>
                </div>
                <div>
                  <dt>兴趣</dt>
                  <dd>{requirements.interests.join('、') || '随行程安排'}</dd>
                </div>
                <div>
                  <dt>住宿</dt>
                  <dd>
                    {[
                      requirements.hotel_area,
                      requirements.room_type,
                      requirements.hotel_max_night && `每晚 ≤ ¥${requirements.hotel_max_night}`,
                      requirements.hotel_max_km && `≤ ${requirements.hotel_max_km} 公里`,
                      requirements.refundable_only && '免费取消',
                    ]
                      .filter(Boolean)
                      .join(' · ') || '不限'}
                  </dd>
                </div>
                <div>
                  <dt>已锁定</dt>
                  <dd>
                    {intake.locks.length
                      ? intake.locks
                          .map((pin) => (pin.leg ?? pin.stay ?? pin.activity)?.name)
                          .join('、')
                      : '0 项'}
                  </dd>
                </div>
              </dl>
              <Button type="primary" block onClick={onGenerate} disabled={!!busy}>
                {busy || '搜索并生成行程'}
                <ArrowRight size={16} />
              </Button>
            </section>
          )}
          <section className="panel sidebar-panel" aria-labelledby="agent-roles-title">
            <div className="section-line">
              <h2 id="agent-roles-title">Agent 分工</h2>
              <Sparkles size={19} aria-hidden="true" />
            </div>
            <ol className="m-0 mt-3 list-none p-0">
              {agentRoles.map(({ name, icon: Icon, colors }) => (
                <li key={name} className="flex items-center gap-[11px] py-2 text-[13px]">
                  <span
                    className={`grid size-8 shrink-0 place-items-center rounded-[9px] ${colors}`}
                  >
                    <Icon size={17} aria-hidden="true" />
                  </span>
                  <strong>{name}</strong>
                </li>
              ))}
            </ol>
          </section>
          <section className="demo-card">
            <div className="section-line">
              <h2>预设方案</h2>
              <FlaskConical size={18} />
            </div>
            <div className="demo-actions">
              <Button
                type="text"
                block
                className="preset-button"
                icon={<ArrowRight size={15} />}
                iconPlacement="end"
                disabled={!!busy}
                onClick={() => onChange(demoDraft())}
              >
                四天杭州自由行
              </Button>
              <Button
                type="text"
                block
                className="preset-button"
                icon={<ArrowRight size={15} />}
                iconPlacement="end"
                disabled={!!busy}
                onClick={() => onChange(demoDraft(8000))}
              >
                ¥8,000 预算重排
              </Button>
              <Button
                type="text"
                block
                className="preset-button"
                icon={<ArrowRight size={15} />}
                iconPlacement="end"
                disabled={!!busy}
                onClick={() => onChange(demoDraft(10000, 'stay'))}
              >
                住宿超时与部分结果
              </Button>
            </div>
          </section>
        </aside>
      </div>
    </>
  )
}
