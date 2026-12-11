import { AudioLines, Laptop, MessageCircle, Plus, X } from "lucide-react";

import type { Conversation } from "../types/voice";

export function conversationTitle(conversation: Conversation) {
  return conversation.title ?? conversation.turns[0]?.transcript ?? "Untitled conversation";
}

interface SidebarProps {
  conversations: Conversation[];
  selectedId: string;
  onSelect: (id: string) => void;
  onNew: () => void;
  onClose?: () => void;
}

export function Sidebar({ conversations, selectedId, onSelect, onNew, onClose }: SidebarProps) {
  return (
    <div className="sidebar-content">
      <div className="sidebar-brand">
        <span className="brand-mark"><AudioLines size={21} aria-hidden="true" /></span>
        <span>Local Voice</span>
        {onClose && (
          <button type="button" className="icon-button ml-auto" aria-label="Close conversations" onClick={onClose}>
            <X size={18} aria-hidden="true" />
          </button>
        )}
      </div>

      <button type="button" className="new-conversation" onClick={onNew}>
        <Plus size={17} aria-hidden="true" />
        New conversation
      </button>

      <nav className="conversation-nav" aria-label="Conversations">
        <h2>Conversations</h2>
        <ul>
          {conversations.map((conversation) => (
            <li key={conversation.id}>
              <button
                type="button"
                className="session-button"
                aria-current={conversation.id === selectedId ? "true" : undefined}
                onClick={() => onSelect(conversation.id)}
              >
                <MessageCircle size={16} aria-hidden="true" />
                <span className="truncate">{conversationTitle(conversation)}</span>
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <div className="sidebar-footer">
        <Laptop size={17} aria-hidden="true" />
        Runs on this Mac
      </div>
    </div>
  );
}
