import { useEffect, useRef, useState } from "react";

import { createConversation, deleteConversation, listConversations, readConversation } from "../lib/conversations";
import type { Conversation, VoiceReply } from "../types/voice";

const INITIAL: Conversation = { id: "initial", turns: [] };

export function useConversations(online: boolean, report: (message: string) => void) {
  const [items, setItems] = useState([INITIAL]);
  const [selectedId, setSelectedId] = useState(INITIAL.id);
  const [historyReady, setHistoryReady] = useState(false);
  const selection = useRef(INITIAL.id);
  const selected = items.find((item) => item.id === selectedId) ?? INITIAL;
  const savedId = selected.saved ? selected.id : null;

  function select(id: string) {
    selection.current = id;
    setSelectedId(id);
  }

  useEffect(() => {
    if (!online || historyReady) return;
    const controller = new AbortController();
    void listConversations(controller.signal).then((saved) => {
      if (controller.signal.aborted) return;
      if (saved.length) {
        const record = saved.map((row) => ({ ...row, turns: [], saved: true }));
        if (selection.current === INITIAL.id) {
          setItems(record);
          select(record[0].id);
        } else {
          setItems((current) => [...current, ...record]);
        }
      }
      setHistoryReady(true);
    }).catch((error: Error) => { if (!controller.signal.aborted) report(error.message); });
    return () => controller.abort();
  }, [online, historyReady, report]);

  useEffect(() => {
    if (!online || !savedId) return;
    const controller = new AbortController();
    void readConversation(savedId, controller.signal).then((turns) => {
      if (controller.signal.aborted) return;
      setItems((current) => current.map((item) => {
        if (item.id !== savedId) return item;
        const existing = new Map(item.turns.map((turn) => [turn.turn_id, turn]));
        const merged = turns.map((turn) => existing.get(turn.turn_id) ?? turn);
        const seen = new Set(turns.map(({ turn_id }) => turn_id));
        return { ...item, turns: [...merged, ...item.turns.filter((turn) => !seen.has(turn.turn_id))] };
      }));
    }).catch((error: Error) => { if (!controller.signal.aborted) report(error.message); });
    return () => controller.abort();
  }, [online, savedId, report]);

  function blank(exclude?: string) {
    const empty = items.find((item) => !item.saved && item.id !== exclude);
    const id = empty?.id ?? crypto.randomUUID();
    if (!empty) setItems((current) => [{ id, turns: [] }, ...current]);
    return id;
  }

  async function ensure(conversation: Conversation, signal: AbortSignal) {
    if (conversation.saved) return conversation.id;
    const id = await createConversation(signal);
    signal.throwIfAborted();
    setItems((current) => current.map((item) => item.id === conversation.id ? { ...item, id, saved: true } : item));
    if (selection.current === conversation.id) select(id);
    return id;
  }

  function append(id: string, turn: VoiceReply) {
    setItems((current) => {
      const item = current.find((row) => row.id === id);
      if (!item) return current;
      const turns = item.turns.some((row) => row.turn_id === turn.turn_id)
        ? item.turns.map((row) => row.turn_id === turn.turn_id ? turn : row)
        : [...item.turns, turn];
      return [{ ...item, turns }, ...current.filter((row) => row.id !== id)];
    });
  }

  async function remove(id: string) {
    await deleteConversation(id);
    const remaining = items.filter((item) => item.id !== id);
    setItems((current) => {
      const retained = current.filter((item) => item.id !== id);
      return retained.length ? retained : [INITIAL];
    });
    if (selection.current === id) select(remaining[0]?.id ?? INITIAL.id);
  }

  return { items, selected, selectedId, selection, select, historyReady, blank, ensure, append, remove };
}
