import { useState } from "react";
import {
  RobotOutlined,
  UserOutlined,
  CopyOutlined,
  CheckOutlined,
  LikeOutlined,
  LikeFilled,
  DislikeOutlined,
  DislikeFilled,
  ReloadOutlined,
} from "@ant-design/icons";
import { Tooltip, message as antdMessage } from "antd";
import { useChatbotStore } from "../store/chatbot.store.js";
import { formatChatTime } from "../utils/chatbot.utils.js";

/**
 * Lightweight formatting helper to render bold markdown and bullet lists safely without external heavy deps.
 */
const renderFormattedContent = (text = "") => {
  if (typeof text !== "string") return null;

  const lines = text.split("\n");
  return lines.map((line, index) => {
    const trimmed = line.trim();
    if (!trimmed) {
      return <div key={index} className="crm-chatbot-message__spacer" />;
    }

    // Bold text parsing (**bold**)
    const parts = line.split(/(\*\*.*?\*\*)/g);
    const formattedLine = parts.map((part, pIdx) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={pIdx}>{part.slice(2, -2)}</strong>;
      }
      return part;
    });

    const isBullet = trimmed.startsWith("- ") || trimmed.startsWith("• ");
    if (isBullet) {
      return (
        <div key={index} className="crm-chatbot-message__bullet-line">
          <span className="crm-chatbot-message__bullet-dot">•</span>
          <span>{formattedLine}</span>
        </div>
      );
    }

    return (
      <div key={index} className="crm-chatbot-message__line">
        {formattedLine}
      </div>
    );
  });
};

const ChatbotMessageItem = ({ message, onRetry }) => {
  const [copied, setCopied] = useState(false);
  const setFeedback = useChatbotStore((state) => state.setFeedback);

  const isUser = message.sender === "user";
  const isError = message.status === "error";

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.text || "");
      setCopied(true);
      antdMessage.success({
        content: "Copied message to clipboard",
        duration: 1.5,
      });
      setTimeout(() => setCopied(false), 2000);
    } catch {
      antdMessage.error({ content: "Failed to copy", duration: 1.5 });
    }
  };

  const handleFeedback = (type) => {
    const nextFeedback = message.feedback === type ? null : type;
    setFeedback(message.id, nextFeedback);
    if (nextFeedback) {
      antdMessage.success({
        content:
          nextFeedback === "like"
            ? "Thanks for your feedback!"
            : "Feedback recorded.",
        duration: 1.5,
      });
    }
  };

  return (
    <div
      className={`crm-chatbot-message ${
        isUser ? "crm-chatbot-message--user" : "crm-chatbot-message--ai"
      } ${isError ? "crm-chatbot-message--error" : ""}`}
    >
      {!isUser && (
        <div className="crm-chatbot-message__avatar">
          <svg
            className="crm-chatbot-message__avatar-icon"
            viewBox="0 0 24 24"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path
              fill="currentColor"
              d="M17.7530511,13.999921 C18.9956918,13.999921 20.0030511,15.0072804 20.0030511,16.249921 L20.0030511,17.1550008 C20.0030511,18.2486786 19.5255957,19.2878579 18.6957793,20.0002733 C17.1303315,21.344244 14.8899962,22.0010712 12,22.0010712 C9.11050247,22.0010712 6.87168436,21.3444691 5.30881727,20.0007885 C4.48019625,19.2883988 4.00354153,18.2500002 4.00354153,17.1572408 L4.00354153,16.249921 C4.00354153,15.0072804 5.01090084,13.999921 6.25354153,13.999921 L17.7530511,13.999921 Z M11.8985607,2.00734093 L12.0003312,2.00049432 C12.380027,2.00049432 12.6938222,2.2826482 12.7434846,2.64872376 L12.7503312,2.75049432 L12.7495415,3.49949432 L16.25,3.5 C17.4926407,3.5 18.5,4.50735931 18.5,5.75 L18.5,10.254591 C18.5,11.4972317 17.4926407,12.504591 16.25,12.504591 L7.75,12.504591 C6.50735931,12.504591 5.5,11.4972317 5.5,10.254591 L5.5,5.75 C5.5,4.50735931 6.50735931,3.5 7.75,3.5 L11.2495415,3.49949432 L11.2503312,2.75049432 C11.2503312,2.37079855 11.5324851,2.05700336 11.8985607,2.00734093 L12.0003312,2.00049432 Z M9.74928905,6.5 C9.05932576,6.5 8.5,7.05932576 8.5,7.74928905 C8.5,8.43925235 9.05932576,8.99857811 9.74928905,8.99857811 C10.4392523,8.99857811 10.9985781,8.43925235 10.9985781,7.74928905 C10.9985781,7.05932576 10.4392523,6.5 9.74928905,6.5 Z M14.2420255,6.5 C13.5520622,6.5 12.9927364,7.05932576 12.9927364,7.74928905 C12.9927364,8.43925235 13.5520622,8.99857811 14.2420255,8.99857811 C14.9319888,8.99857811 15.4913145,8.43925235 15.4913145,7.74928905 C15.4913145,7.05932576 14.9319888,6.5 14.2420255,6.5 Z"
            />
          </svg>
        </div>
      )}

      <div className="crm-chatbot-message__body">
        <div className="crm-chatbot-message__bubble">
          <div className="crm-chatbot-message__content">
            {renderFormattedContent(message.text)}
          </div>

          {isError && onRetry && (
            <div className="crm-chatbot-message__error-actions">
              <button
                type="button"
                className="crm-chatbot-message__retry-btn"
                onClick={onRetry}
              >
                <ReloadOutlined /> Retry Connection
              </button>
            </div>
          )}
        </div>

        <div className="crm-chatbot-message__meta">
          <span className="crm-chatbot-message__timestamp">
            {formatChatTime(message.timestamp)}
          </span>

          {!isUser && !isError && (
            <div className="crm-chatbot-message__actions">
              <Tooltip title={copied ? "Copied!" : "Copy message"}>
                <button
                  type="button"
                  className="crm-chatbot-message__action-btn"
                  onClick={handleCopy}
                >
                  {copied ? (
                    <CheckOutlined className="text-success" />
                  ) : (
                    <CopyOutlined />
                  )}
                </button>
              </Tooltip>

              <Tooltip title="Helpful">
                <button
                  type="button"
                  className={`crm-chatbot-message__action-btn ${
                    message.feedback === "like" ? "is-active" : ""
                  }`}
                  onClick={() => handleFeedback("like")}
                >
                  {message.feedback === "like" ? (
                    <LikeFilled />
                  ) : (
                    <LikeOutlined />
                  )}
                </button>
              </Tooltip>

              <Tooltip title="Not helpful">
                <button
                  type="button"
                  className={`crm-chatbot-message__action-btn ${
                    message.feedback === "dislike" ? "is-active" : ""
                  }`}
                  onClick={() => handleFeedback("dislike")}
                >
                  {message.feedback === "dislike" ? (
                    <DislikeFilled />
                  ) : (
                    <DislikeOutlined />
                  )}
                </button>
              </Tooltip>
            </div>
          )}
        </div>
      </div>

      {isUser && (
        <div className="crm-chatbot-message__avatar crm-chatbot-message__avatar--user">
          <UserOutlined />
        </div>
      )}
    </div>
  );
};

export default ChatbotMessageItem;
