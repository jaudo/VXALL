// One way to ask the Python side: through the window (WebKit's message
// handler, which answers) or, in a browser, over 127.0.0.1 (app.py --serve).

type Answer<T> = { ok: true; value: T } | { ok: false; error: string };

type Handler = { postMessage(text: string): Promise<string> };

function handler(): Handler | undefined {
  return (window as unknown as { webkit?: { messageHandlers?: { bridge?: Handler } } }).webkit?.messageHandlers
    ?.bridge;
}

export async function call<T>(method: string, args?: unknown): Promise<T> {
  const request = JSON.stringify({ method, args: args ?? null });
  const native = handler();
  let answer: Answer<T>;
  if (native) {
    answer = JSON.parse(await native.postMessage(request));
  } else {
    const reply = await fetch('/bridge', { method: 'POST', body: request });
    answer = await reply.json();
  }
  if (!answer.ok) throw new Error(answer.error);
  return answer.value;
}

export async function copy(text: string): Promise<boolean> {
  if (handler()) return call<boolean>('copy', text);
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
