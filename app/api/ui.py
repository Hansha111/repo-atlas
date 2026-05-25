from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["ui"])


@router.get("/", response_class=HTMLResponse)
def ui_home() -> str:
    return """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>RepoAtlas</title>
  <style>
    :root {
      --bg: #eef3ed;
      --panel: #fbfcfa;
      --line: #cfd9cd;
      --ink: #182416;
      --muted: #647260;
      --accent: #2f6f3e;
      --accent-ink: #ffffff;
      --code-bg: #101811;
      --code-ink: #d8f5d2;
      --warn: #8a5a00;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: Aptos, "Segoe UI", sans-serif;
      color: var(--ink);
      background: linear-gradient(180deg, #f7faf6 0%, var(--bg) 100%);
    }
    .app {
      display: grid;
      grid-template-columns: 300px minmax(0, 1fr);
      min-height: 100vh;
    }
    aside {
      border-right: 1px solid var(--line);
      background: #f8faf7;
      padding: 20px;
    }
    main {
      display: grid;
      grid-template-rows: auto minmax(0, 1fr) auto;
      min-height: 100vh;
    }
    header {
      border-bottom: 1px solid var(--line);
      padding: 18px 24px;
      background: rgba(251, 252, 250, .9);
    }
    h1 {
      font-size: 22px;
      line-height: 1.2;
      margin: 0;
      letter-spacing: 0;
    }
    label {
      display: block;
      margin-top: 16px;
      color: var(--muted);
      font-size: 13px;
      font-weight: 700;
    }
    input, textarea, button {
      width: 100%;
      margin-top: 8px;
      border-radius: 6px;
      font: inherit;
    }
    input, textarea {
      border: 1px solid var(--line);
      background: #ffffff;
      color: var(--ink);
      padding: 10px 11px;
    }
    textarea {
      min-height: 64px;
      resize: vertical;
    }
    button {
      border: 0;
      background: var(--accent);
      color: var(--accent-ink);
      padding: 10px 12px;
      font-weight: 700;
      cursor: pointer;
    }
    button.secondary {
      background: #e4ece2;
      color: var(--ink);
    }
    .status {
      min-height: 22px;
      margin-top: 12px;
      color: var(--muted);
      font-size: 13px;
      overflow-wrap: anywhere;
    }
    .chat {
      overflow: auto;
      padding: 24px;
    }
    .message {
      max-width: 920px;
      margin: 0 0 18px;
    }
    .message.user {
      margin-left: auto;
      max-width: 720px;
      background: #e7efe5;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px 14px;
    }
    .assistant-body {
      display: grid;
      gap: 12px;
    }
    .answer-box, .evidence-box, .meta-box {
      border: 1px solid var(--line);
      background: var(--panel);
      border-radius: 8px;
      padding: 14px;
    }
    .answer-box {
      font-size: 16px;
      line-height: 1.55;
      white-space: pre-wrap;
    }
    .evidence-title, .meta-title {
      margin: 0 0 8px;
      color: var(--muted);
      font-size: 13px;
      font-weight: 800;
      text-transform: uppercase;
    }
    pre {
      margin: 0;
      padding: 12px;
      border-radius: 6px;
      overflow: auto;
      background: var(--code-bg);
      color: var(--code-ink);
      font-family: "Cascadia Code", Consolas, monospace;
      font-size: 13px;
      line-height: 1.45;
    }
    .meta-box {
      color: var(--muted);
      font-size: 13px;
    }
    .warn {
      color: var(--warn);
      font-weight: 700;
    }
    .composer {
      border-top: 1px solid var(--line);
      background: rgba(251, 252, 250, .95);
      padding: 16px 24px;
    }
    .composer-row {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 110px;
      gap: 10px;
      max-width: 920px;
      margin: 0 auto;
    }
    @media (max-width: 760px) {
      .app { grid-template-columns: 1fr; }
      aside { border-right: 0; border-bottom: 1px solid var(--line); }
      main { min-height: 70vh; }
      .composer-row { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="app">
    <aside>
      <h1>RepoAtlas Query Console</h1>
      <label for="sessionName">Session</label>
      <input id="sessionName" value="repo-chat" />
      <button class="secondary" onclick="createSession()">Create Session</button>
      <label for="repoId">Repository ID</label>
      <input id="repoId" placeholder="repo_..." />
      <div id="sessionInfo" class="status"></div>
    </aside>
    <main>
      <header>
        <h1>Repository Chat</h1>
      </header>
      <section id="chat" class="chat" aria-live="polite"></section>
      <section class="composer">
        <div class="composer-row">
          <textarea id="question" placeholder="Ask about the repository..."></textarea>
          <button onclick="ask()">Send</button>
        </div>
      </section>
    </main>
  </div>
  <script>
    let sessionId = null;

    function escapeHtml(value) {
      return String(value)
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
    }

    async function createSession() {
      const name = document.getElementById('sessionName').value.trim() || 'repo-chat';
      const r = await fetch('/api/v1/sessions', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name})
      });
      const j = await r.json();
      sessionId = j.session_id;
      document.getElementById('sessionInfo').textContent = 'Session: ' + sessionId;
    }

    function appendUser(question) {
      const chat = document.getElementById('chat');
      chat.insertAdjacentHTML('beforeend', '<div class="message user">' + escapeHtml(question) + '</div>');
      chat.scrollTop = chat.scrollHeight;
    }

    function appendAssistant(payload) {
      const chat = document.getElementById('chat');
      const warnings = payload.warnings && payload.warnings.length
        ? '<span class="warn">' + escapeHtml(payload.warnings.join(', ')) + '</span>'
        : 'none';
      const evidence = (payload.code_context || []).map(item => {
        const title = item.file_path + ':' + item.start_line + '-' + item.end_line;
        return escapeHtml(title) + '\\n' + escapeHtml(item.code);
      }).join('\\n\\n');
      chat.insertAdjacentHTML('beforeend', `
        <div class="message assistant">
          <div class="assistant-body">
            <div class="answer-box">${escapeHtml(payload.answer || '')}</div>
            <div class="evidence-box">
              <div class="evidence-title">Evidence</div>
              <pre>${evidence || 'No code context returned.'}</pre>
            </div>
            <div class="meta-box">
              <div class="meta-title">Metadata</div>
              model: ${escapeHtml(payload.model || 'unknown')} |
              confidence: ${escapeHtml(payload.retrieval_confidence)} |
              latency: ${escapeHtml(payload.latency_ms)}ms |
              warnings: ${warnings}
            </div>
          </div>
        </div>
      `);
      chat.scrollTop = chat.scrollHeight;
    }

    async function ask() {
      if (!sessionId) await createSession();
      const repo_id = document.getElementById('repoId').value.trim();
      const question = document.getElementById('question').value.trim();
      if (!repo_id || !question) return;
      document.getElementById('question').value = '';
      appendUser(question);
      const payload = {repo_id, question, include_sources: true, session_id: sessionId};
      const r = await fetch('/api/v1/query', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      const j = await r.json();
      if (!r.ok) {
        appendAssistant({answer: JSON.stringify(j), code_context: [], warnings: ['request-failed'], model: 'none', retrieval_confidence: 0, latency_ms: 0});
        return;
      }
      appendAssistant(j);
    }
  </script>
</body>
</html>
""".strip()
