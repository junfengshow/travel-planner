import {
  ArrowUpRight,
  BusFront,
  CalendarDays,
  CarFront,
  CircleDollarSign,
  Info,
  MapPin,
  Mountain,
  Plane,
  Route,
  TrainFront,
  Users,
  Utensils,
} from 'lucide-react'
import { useId, useState } from 'react'
import type { Activity, Day, Itinerary as Plan, ItineraryStage, Transport } from './types'

const modes = {
  rail: { icon: TrainFront, label: '高铁 / 火车' },
  flight: { icon: Plane, label: '飞机' },
  car: { icon: CarFront, label: '自驾' },
  transit: { icon: BusFront, label: '公共交通' },
  other: { icon: Route, label: '其他交通' },
}
const cny = new Intl.NumberFormat('zh-CN', {
  style: 'currency',
  currency: 'CNY',
  maximumFractionDigits: 0,
})

function mapSearch(city: string, keyword: string) {
  const params = new URLSearchParams({ city, keyword, src: 'travel-agent' })
  return `https://uri.amap.com/search?${params}`
}

function TravelLeg({ leg, localDestination }: { leg: Transport; localDestination: boolean }) {
  const { icon: Icon, label } = modes[leg.mode]
  const railLink = leg.mode === 'rail' && localDestination
  const url = railLink ? 'https://www.12306.cn/' : 'https://flights.ctrip.com/'
  return (
    <div className="leg">
      <div className="leg-type">
        <Icon aria-hidden="true" />
        {leg.direction === 'outbound' ? '去程' : '返程'} <span>{label}</span>
      </div>
      <h4>
        {leg.from} <span aria-label="至">→</span> {leg.to}
      </h4>
      <p>{leg.note}</p>
      {(railLink || leg.mode === 'flight') && (
        <a className="text-link" href={url} target="_blank" rel="noreferrer">
          {railLink ? '查火车票' : '查机票'} <ArrowUpRight aria-hidden="true" />
        </a>
      )}
    </div>
  )
}

function Stop({ activity, city }: { activity: Activity; city: string }) {
  const food = activity.kind === 'food'
  const Icon = food ? Utensils : Mountain
  const keyword = food ? `${activity.area} ${activity.name}` : activity.name
  return (
    <li className="stop">
      <span className="stop-time">{activity.time}</span>
      <span className={`stop-icon ${food ? 'food' : ''}`}>
        <Icon aria-hidden="true" />
      </span>
      <div className="stop-body">
        <h4>{activity.name}</h4>
        <span className="stop-area">{activity.area}</span>
        <p>{activity.detail}</p>
      </div>
      <a
        className="map-link"
        href={mapSearch(city, keyword)}
        target="_blank"
        rel="noreferrer"
        aria-label={`在地图查找${activity.name}`}
      >
        <MapPin aria-hidden="true" />
        <span>地图</span>
      </a>
    </li>
  )
}

function ItineraryDays({ days, city }: { days: Day[]; city: string }) {
  const [selectedDay, setSelectedDay] = useState(0)
  const day = days[selectedDay]

  return (
    <div className="result-section">
      <h3 className="subheading">
        <CalendarDays aria-hidden="true" /> 每日行程
      </h3>
      <div className="days" role="group" aria-label="选择行程日期">
        {days.map((entry, index) => (
          <button
            type="button"
            key={entry.number}
            aria-pressed={selectedDay === index}
            onClick={() => setSelectedDay(index)}
          >
            第 {entry.number} 天
          </button>
        ))}
      </div>
      <div className="day-content">
        <div className="day-title">
          <div>
            <h4>{day.title}</h4>
            <p>{day.area}</p>
          </div>
          {day.date && <time dateTime={day.date}>{day.date.slice(5).replace('-', '/')}</time>}
        </div>
        <div className="getting-around">
          <BusFront aria-hidden="true" />
          <p>{day.gettingAround}</p>
        </div>
        <ol className="timeline">
          {day.activities.map((activity) => (
            <Stop key={activity.time} activity={activity} city={city} />
          ))}
        </ol>
      </div>
    </div>
  )
}

interface Props {
  plan: Plan
  localDestinations: string[]
  stage?: ItineraryStage
}

export function Itinerary({ plan, localDestinations, stage = 'complete' }: Props) {
  const heading = useId()
  const { trip, days, allocations, notices, source, transport } = plan
  const localDestination =
    source === 'local' || localDestinations.includes(trip.destination.replace(/市$/, ''))

  return (
    <section className="panel result-panel" aria-labelledby={heading}>
      <div className="result-heading">
        <div>
          <span className="result-route">
            <MapPin aria-hidden="true" /> {trip.origin} → {trip.destination}
          </span>
          <h2 id={heading}>
            {trip.destination}
            {trip.days}日游
          </h2>
          <div className="trip-meta">
            <span>
              <CalendarDays aria-hidden="true" />
              {trip.startDate ?? '日期待定'}
            </span>
            <span>
              <Users aria-hidden="true" />
              {trip.travelers} 人
            </span>
          </div>
        </div>
        <span className="source">
          <span className="status-dot" />
          {source === 'agent' ? 'AI 规划' : '本地资料'}
        </span>
      </div>

      {stage !== 'overview' && transport.length > 0 && (
        <div className="result-section">
          <h3 className="subheading">
            <Route aria-hidden="true" /> 往返交通
          </h3>
          <div className="legs">
            {transport.map((leg) => (
              <TravelLeg leg={leg} localDestination={localDestination} key={leg.direction} />
            ))}
          </div>
        </div>
      )}

      {(stage === 'days' || stage === 'complete') && (
        <ItineraryDays days={days} city={trip.destination} />
      )}

      {stage === 'complete' && trip.budget !== null && (
        <div className="result-section">
          <h3 className="subheading">
            <CircleDollarSign aria-hidden="true" /> 预算分配参考{' '}
            <span>{cny.format(trip.budget)}</span>
          </h3>
          <dl className="allocation">
            {allocations.map(({ label, amount }) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{cny.format(amount)}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {stage === 'complete' && (
        <div className="notices">
          <Info aria-hidden="true" />
          <ul>
            {notices.map((notice, index) => (
              <li key={index}>{notice}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
