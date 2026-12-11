import { ArrowUp } from "lucide-react";
import { useState, type FormEvent } from "react";

const MAX_MESSAGE_LENGTH = 1500;

export function TextComposer({ available, onSend }: {
  available: boolean;
  onSend: (message: string) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState("");
  const canSend = available && !!draft.trim();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSend) return;
    const message = draft;
    if (await onSend(message.trim())) setDraft((current) => current === message ? "" : current);
  }

  return (
    <form className="text-composer" aria-label="Send a text message" onSubmit={submit}>
      <input
        type="text"
        aria-label="Type a message"
        placeholder="Type a message"
        autoComplete="off"
        enterKeyHint="send"
        maxLength={MAX_MESSAGE_LENGTH}
        value={draft}
        onChange={(event) => setDraft(event.currentTarget.value)}
      />
      <button type="submit" className="text-send-button" aria-label="Send text message" disabled={!canSend}>
        <ArrowUp size={16} aria-hidden="true" /> Send
      </button>
    </form>
  );
}
