import {
  RobotOutlined,
  SoundOutlined,
  AudioMutedOutlined,
  DeleteOutlined,
  DownloadOutlined,
  FullscreenOutlined,
  FullscreenExitOutlined,
  MinusOutlined,
  CloseOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import { Tooltip, Popconfirm, Dropdown, Button } from "antd";
import { useChatbotStore } from "../store/chatbot.store.js";
import { exportChatTranscript } from "../utils/chatbot.utils.js";

const ChatbotHeader = () => {
  const {
    serverStatus,
    soundEnabled,
    isFullScreen,
    messages,
    toggleSound,
    toggleFullScreen,
    toggleMinimize,
    toggleOpen,
    clearHistory,
    checkServerHealth,
  } = useChatbotStore();

  const handleExport = (format) => {
    exportChatTranscript(messages, format);
  };

  const exportMenuItems = [
    {
      key: "txt",
      label: "Export as TXT file",
      onClick: () => handleExport("txt"),
    },
    {
      key: "json",
      label: "Export as JSON file",
      onClick: () => handleExport("json"),
    },
  ];

  const isOnline = serverStatus === "online";
  const isChecking = serverStatus === "checking";

  return (
    <header className="crm-chatbot-header">
      <div className="crm-chatbot-header__brand">
        <div className="crm-chatbot-header__avatar-wrapper">
          <div className="crm-chatbot-header__avatar">
            <svg
              className="crm-chatbot-header__avatar-icon"
              viewBox="0 0 24 24"
              xmlns="http://www.w3.org/2000/svg"
            >
              <path
                fill="currentColor"
                d="M17.7530511,13.999921 C18.9956918,13.999921 20.0030511,15.0072804 20.0030511,16.249921 L20.0030511,17.1550008 C20.0030511,18.2486786 19.5255957,19.2878579 18.6957793,20.0002733 C17.1303315,21.344244 14.8899962,22.0010712 12,22.0010712 C9.11050247,22.0010712 6.87168436,21.3444691 5.30881727,20.0007885 C4.48019625,19.2883988 4.00354153,18.2500002 4.00354153,17.1572408 L4.00354153,16.249921 C4.00354153,15.0072804 5.01090084,13.999921 6.25354153,13.999921 L17.7530511,13.999921 Z M11.8985607,2.00734093 L12.0003312,2.00049432 C12.380027,2.00049432 12.6938222,2.2826482 12.7434846,2.64872376 L12.7503312,2.75049432 L12.7495415,3.49949432 L16.25,3.5 C17.4926407,3.5 18.5,4.50735931 18.5,5.75 L18.5,10.254591 C18.5,11.4972317 17.4926407,12.504591 16.25,12.504591 L7.75,12.504591 C6.50735931,12.504591 5.5,11.4972317 5.5,10.254591 L5.5,5.75 C5.5,4.50735931 6.50735931,3.5 7.75,3.5 L11.2495415,3.49949432 L11.2503312,2.75049432 C11.2503312,2.37079855 11.5324851,2.05700336 11.8985607,2.00734093 L12.0003312,2.00049432 Z M9.74928905,6.5 C9.05932576,6.5 8.5,7.05932576 8.5,7.74928905 C8.5,8.43925235 9.05932576,8.99857811 9.74928905,8.99857811 C10.4392523,8.99857811 10.9985781,8.43925235 10.9985781,7.74928905 C10.9985781,7.05932576 10.4392523,6.5 9.74928905,6.5 Z M14.2420255,6.5 C13.5520622,6.5 12.9927364,7.05932576 12.9927364,7.74928905 C12.9927364,8.43925235 13.5520622,8.99857811 14.2420255,8.99857811 C14.9319888,8.99857811 15.4913145,8.43925235 15.4913145,7.74928905 C15.4913145,7.05932576 14.9319888,6.5 14.2420255,6.5 Z"
              />
            </svg>
          </div>
          <span
            className={`crm-chatbot-header__status-dot crm-chatbot-header__status-dot--${serverStatus}`}
            title={`Backend Service: ${serverStatus}`}
          />
        </div>

        <div className="crm-chatbot-header__info">
          <div className="crm-chatbot-header__title">CRM AI Assistant</div>
        </div>
      </div>

      <div className="crm-chatbot-header__actions">
        <Tooltip
          title={
            soundEnabled
              ? "Mute sound notifications"
              : "Unmute sound notifications"
          }
        >
          <button
            type="button"
            className={`crm-chatbot-header__icon-btn ${soundEnabled ? "is-active" : ""}`}
            onClick={toggleSound}
          >
            {soundEnabled ? <SoundOutlined /> : <AudioMutedOutlined />}
          </button>
        </Tooltip>

        <Dropdown
          menu={{ items: exportMenuItems }}
          trigger={["click"]}
          placement="bottomRight"
        >
          <Tooltip title="Download chat transcript">
            <button type="button" className="crm-chatbot-header__icon-btn">
              <DownloadOutlined />
            </button>
          </Tooltip>
        </Dropdown>

        <Popconfirm
          title="Clear Conversation"
          description="Are you sure you want to clear your chat history?"
          onConfirm={clearHistory}
          okText="Clear"
          cancelText="Cancel"
          placement="bottomRight"
        >
          <Tooltip title="Clear chat history">
            <button type="button" className="crm-chatbot-header__icon-btn">
              <DeleteOutlined />
            </button>
          </Tooltip>
        </Popconfirm>

        <Tooltip title={isFullScreen ? "Exit full screen" : "Expand window"}>
          <button
            type="button"
            className="crm-chatbot-header__icon-btn"
            onClick={toggleFullScreen}
          >
            {isFullScreen ? <FullscreenExitOutlined /> : <FullscreenOutlined />}
          </button>
        </Tooltip>

        <Tooltip title="Close">
          <button
            type="button"
            className="crm-chatbot-header__icon-btn crm-chatbot-header__icon-btn--close"
            onClick={() => toggleOpen(false)}
          >
            <CloseOutlined />
          </button>
        </Tooltip>
      </div>
    </header>
  );
};

export default ChatbotHeader;
