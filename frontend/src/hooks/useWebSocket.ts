import { useEffect, useRef, useState, useCallback } from "react";
import type { Finding } from "../lib/api";

interface WsMessage {
  type: "progress" | "finding" | "done";
  status?: string;
  data?: Finding;
  exploration_id?: string;
  finding_count?: number;
}

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [liveFindings, setLiveFindings] = useState<Finding[]>([]);
  const [done, setDone] = useState(false);

  const connect = useCallback((explorationId: string) => {
    setStatus(null);
    setLiveFindings([]);
    setDone(false);

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws/explore/${explorationId}`);
    wsRef.current = ws;

    ws.onmessage = (event) => {
      const msg: WsMessage = JSON.parse(event.data);
      if (msg.type === "progress") {
        setStatus(msg.status ?? null);
      } else if (msg.type === "finding" && msg.data) {
        setLiveFindings((prev) => [...prev, msg.data!]);
      } else if (msg.type === "done") {
        setDone(true);
        setStatus("complete");
      }
    };

    ws.onerror = () => setStatus("error");
    ws.onclose = () => {
      if (!wsRef.current) return;
      wsRef.current = null;
      setDone((prev) => {
        if (!prev) setStatus("error");
        return true;
      });
    };
  }, []);

  const disconnect = useCallback(() => {
    wsRef.current?.close();
    wsRef.current = null;
  }, []);

  useEffect(() => {
    return () => { wsRef.current?.close(); };
  }, []);

  return { connect, disconnect, status, liveFindings, done };
}
