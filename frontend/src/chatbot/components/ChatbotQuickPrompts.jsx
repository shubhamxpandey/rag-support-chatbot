import {
  SearchOutlined,
  DollarOutlined,
  CheckCircleOutlined,
  CalendarOutlined,
  LineChartOutlined,
  BulbOutlined,
} from '@ant-design/icons'
import { useChatbotStore } from '../store/chatbot.store.js'

const STARTER_PROMPTS = [
  {
    id: 'leads',
    icon: <SearchOutlined />,
    label: 'Assigned Leads',
    prompt: 'How many leads are assigned to me?',
  },
  {
    id: 'deals',
    icon: <DollarOutlined />,
    label: 'Show Recent Deals',
    prompt: 'Show my recent deals and current stages',
  },
  {
    id: 'todos',
    icon: <CheckCircleOutlined />,
    label: 'Check My To-Dos',
    prompt: 'What are my pending todos for today?',
  },
  {
    id: 'meetings',
    icon: <CalendarOutlined />,
    label: 'Upcoming Meetings',
    prompt: 'List my upcoming meetings and schedule',
  },
]

const ChatbotQuickPrompts = () => {
  const sendMessage = useChatbotStore((state) => state.sendMessage)

  const handlePromptClick = (promptText) => {
    sendMessage(promptText)
  }

  return (
    <div className="crm-chatbot-quick-prompts">
      <div className="crm-chatbot-quick-prompts__title">Quick CRM Starter Questions</div>
      <div className="crm-chatbot-quick-prompts__grid">
        {STARTER_PROMPTS.map((item) => (
          <button
            key={item.id}
            type="button"
            className="crm-chatbot-quick-prompts__chip"
            onClick={() => handlePromptClick(item.prompt)}
          >
            <span className="crm-chatbot-quick-prompts__chip-icon">{item.icon}</span>
            <span className="crm-chatbot-quick-prompts__chip-label">{item.label}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

export default ChatbotQuickPrompts
