import { useState } from 'react'
import { RobotOutlined } from '@ant-design/icons'
import { ChatTranscript } from './ChatPanel'

const examples = [
  { question: 'What is your return policy?', reply: 'You can return unused items within 30 days of delivery.', source: 'Returns & refunds' },
  { question: 'How long does shipping take?', reply: 'Standard shipping takes 3–5 business days after dispatch.', source: 'Shipping guide' },
]

export default function ChatExample() {
  const [selected, setSelected] = useState(0)
  const example = examples[selected]
  const turns = [{
    id: selected,
    client_id: selected,
    question: example.question,
    reply: example.reply,
    sources: [{ title: example.source }],
  }]

  return (
    <section className="site-example" aria-labelledby="site-example-title">
      <header className="site-example-heading">
        <span className="site-example-icon" aria-hidden="true"><RobotOutlined /></span>
        <div>
          <h2 id="site-example-title">Store assistant</h2>
          <span>Example conversation</span>
        </div>
      </header>
      <ChatTranscript turns={turns} />
      <div className="site-example-prompts" role="group" aria-label="Example questions">
        {examples.map((item, index) => (
          <button key={item.question} type="button" aria-pressed={selected === index} onClick={() => setSelected(index)}>
            {index === 0 ? 'Returns' : 'Shipping'}
          </button>
        ))}
      </div>
    </section>
  )
}
