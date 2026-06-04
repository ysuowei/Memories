/**
 * 自定义 Chat Transport：把后端现有 SSE 协议（event: delta/meta/done/error）
 * 转成 AI SDK 期望的 UIMessageChunk 流。
 *
 * 后端协议保持不变，所有适配在这里完成。
 *
 * 后端帧 → AI SDK chunk 映射：
 *   delta {text}           → text-delta
 *   meta  {memory_id,...}  → data-meta（自定义 data part，前端读 message.parts 渲染 Sources）
 *   done  {}               → finish
 *   error {message}        → 抛错让 useChat.onError 接住
 */
import { fetchEventSource } from '@microsoft/fetch-event-source';
import { API_BASE_URL } from '@/utils/constants';
import { getToken } from '@/utils/storage';

interface SendMessagesOptions {
  abortSignal?: AbortSignal;
  messages: Array<{ role: string; parts?: Array<{ type: string; text?: string }>; content?: string }>;
  body?: object;
}

export interface BackendSSETransportOptions {
  /** 取当前 sessionId（来自路由参数 / sessionStore） */
  getSessionId: () => string | null;
}

function lastUserText(messages: SendMessagesOptions['messages']): string {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.role !== 'user') continue;
    if (m.parts?.length) {
      const text = m.parts.filter((p) => p.type === 'text').map((p) => p.text ?? '').join('');
      if (text) return text;
    }
    if (m.content) return m.content;
  }
  return '';
}

export class BackendSSETransport {
  constructor(private opts: BackendSSETransportOptions) {}

  async sendMessages(options: SendMessagesOptions): Promise<ReadableStream<any>> {
    const { abortSignal, messages, body } = options;
    const message = lastUserText(messages);
    const sessionId = this.opts.getSessionId();
    const token = getToken();
    const url = (API_BASE_URL || '') + '/chat';
    const requestBody: Record<string, unknown> = {
      session_id: sessionId,
      message,
      stream: true,
      ...((body ?? {}) as Record<string, unknown>),
    };

    const messageId = `msg_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;

    return new ReadableStream({
      async start(controller) {
        let textStarted = false;
        try {
          await fetchEventSource(url, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: token ? `Bearer ${token}` : '',
            },
            body: JSON.stringify(requestBody),
            signal: abortSignal,
            openWhenHidden: true,
            onopen: async (resp) => {
              if (!resp.ok) {
                const text = await resp.text().catch(() => '');
                throw new Error(`http ${resp.status}: ${text || resp.statusText}`);
              }
              controller.enqueue({ type: 'start', messageId });
              controller.enqueue({ type: 'start-step' });
            },
            onmessage: (event) => {
              const eventType = event.event || 'message';
              let data: any = {};
              try {
                data = event.data ? JSON.parse(event.data) : {};
              } catch {
                return;
              }
              if (eventType === 'delta') {
                if (!textStarted) {
                  controller.enqueue({ type: 'text-start', id: messageId });
                  textStarted = true;
                }
                controller.enqueue({ type: 'text-delta', id: messageId, delta: data.text ?? '' });
              } else if (eventType === 'meta') {
                controller.enqueue({
                  type: 'data-meta',
                  id: messageId,
                  data,
                });
              } else if (eventType === 'done') {
                if (textStarted) {
                  controller.enqueue({ type: 'text-end', id: messageId });
                  textStarted = false;
                }
                controller.enqueue({ type: 'finish-step' });
                controller.enqueue({ type: 'finish' });
                controller.close();
              } else if (eventType === 'error') {
                throw new Error(data.message || 'stream error');
              }
            },
            onerror: (err) => {
              throw err;
            },
            onclose: () => {
              if (textStarted) {
                controller.enqueue({ type: 'text-end', id: messageId });
              }
            },
          });
        } catch (err) {
          controller.error(err);
        }
      },
    });
  }

  async reconnectToStream(): Promise<ReadableStream<any> | null> {
    return null;
  }
}
