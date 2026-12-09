import { Tag } from 'antd'
import { formatDuration } from '../format/time'
import type { JudgeDimension, JudgeResult } from './types'

const dimensions: [JudgeDimension, string][] = [
  ['preference_fit', '偏好匹配'],
  ['pacing', '行程节奏'],
  ['routing', '路线衔接'],
  ['practicality', '可执行性'],
]

export function JudgeReport({ result }: { result: JudgeResult }) {
  if (result.status !== 'scored') {
    return (
      <div className="evaluation-judge">
        <div className="section-line">
          <h4>LLM 评分</h4>
          <Tag
            color={result.status === 'skipped' ? 'default' : 'error'}
            data-status={result.status}
            className="m-0"
          >
            {result.status === 'skipped' ? '已跳过' : '评分失败'}
          </Tag>
        </div>
        <p className="evaluation-judge-summary">{result.message}</p>
      </div>
    )
  }

  return (
    <div className="evaluation-judge">
      <div className="section-line">
        <h4>LLM 评分</h4>
        <span className="muted">
          {result.score} / 5 · {formatDuration(result.duration_ms)}
        </span>
      </div>
      <p className="evaluation-judge-summary">{result.feedback.summary}</p>
      <ul className="evaluation-judge-dimensions">
        {dimensions.map(([key, label]) => (
          <li key={key}>
            <div className="section-line">
              <strong>{label}</strong>
              <span className="muted">{result.feedback[key].score} / 5</span>
            </div>
            <p>{result.feedback[key].reason}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}
