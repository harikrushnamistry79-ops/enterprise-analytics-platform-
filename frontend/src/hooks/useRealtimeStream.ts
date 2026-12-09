import { useEffect, useRef, useState } from "react";
import type { StreamEventItem } from "@/types/platform";

export function useRealtimeStream(token: string | null, enabled: boolean) {
  const [connectionState, setConnectionState] = useState<"offline" | "connecting" | "connected">(
    "offline"
  );
  const [liveEvents, setLiveEvents] = useState<StreamEventItem[]>([]);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!enabled || !token) {
      setConnectionState("offline");
      return;
    }

    const baseWs =
      import.meta.env.VITE_WS_BASE_URL ||
      `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/ws/v1`;
    const url = `${baseWs.replace(/\/$/, "")}/stream?token=${encodeURIComponent(token)}`;

    setConnectionState("connecting");
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnectionState("connected");
    };

    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data) as StreamEventItem & { type?: string };
        if (parsed.type === "connected" || parsed.type === "error") return;
        setLiveEvents((prev) => [parsed, ...prev].slice(0, 50));
      } catch {
        // Ignore malformed frame
      }
    };

    ws.onerror = () => {
      setConnectionState("offline");
    };

    ws.onclose = () => {
      setConnectionState("offline");
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [token, enabled]);

  return { connectionState, liveEvents };
}
