package tui

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"html"
	"net"
	"net/http"
	"os"
	"os/exec"
	"runtime"
	"strings"
	"sync"
	"time"
)

type AuthApproval struct {
	AuthID     string
	VerifyCode string
	AuthCode   string
	Token      string
	Operator   string
	Agent      AgentEntry
	APIKey     string
	ApprovedAt string
}

type BrowserAuthFlow struct {
	AuthID     string
	VerifyCode string
	AuthCode   string // expected copyable authorization code
	URL        string
	Agent      AgentEntry
	Workspace  string
	PublicKey  string

	mu       sync.Mutex
	approved *AuthApproval
	doneCh   chan AuthApproval
	server   *http.Server
	listener net.Listener
}

func randomHex(nBytes int) string {
	b := make([]byte, nBytes)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

func randomVerifyCode() string {
	b := make([]byte, 2)
	_, _ = rand.Read(b)
	n := (int(b[0])<<8|int(b[1]))%9000 + 1000
	return fmt.Sprintf("INTL-%04d", n)
}

func startBrowserAuthFlow(ag AgentEntry, workspace, pubKey string) (*BrowserAuthFlow, error) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return nil, err
	}
	port := ln.Addr().(*net.TCPAddr).Port
	authID := "auth_" + randomHex(8)
	verifyCode := randomVerifyCode()
	authCode := "INTL-AUTH-" + strings.ToUpper(randomHex(6))

	flow := &BrowserAuthFlow{
		AuthID:     authID,
		VerifyCode: verifyCode,
		AuthCode:   authCode,
		URL:        fmt.Sprintf("http://127.0.0.1:%d/auth?id=%s", port, authID),
		Agent:      ag,
		Workspace:  workspace,
		PublicKey:  pubKey,
		doneCh:     make(chan AuthApproval, 1),
		listener:   ln,
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/auth", flow.handlePage)
	mux.HandleFunc("/api/authorize", flow.handleAuthorize)
	mux.HandleFunc("/api/status", flow.handleStatus)

	flow.server = &http.Server{
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		_ = flow.server.Serve(ln)
	}()

	return flow, nil
}

func (f *BrowserAuthFlow) OpenBrowser() {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.Command("open", f.URL)
	case "windows":
		cmd = exec.Command("cmd", "/c", "start", f.URL)
	default:
		cmd = exec.Command("xdg-open", f.URL)
	}
	_ = cmd.Start()
}

func (f *BrowserAuthFlow) Close() {
	if f.server != nil {
		ctx, cancel := context.WithTimeout(context.Background(), 500*time.Millisecond)
		defer cancel()
		_ = f.server.Shutdown(ctx)
	}
}

func (f *BrowserAuthFlow) VerifyManualCode(raw string) (*AuthApproval, bool) {
	cleaned := strings.TrimSpace(raw)
	if cleaned == "" {
		return nil, false
	}
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.approved != nil && (strings.EqualFold(cleaned, f.approved.AuthCode) || strings.EqualFold(cleaned, f.VerifyCode)) {
		return f.approved, true
	}
	if strings.EqualFold(cleaned, f.AuthCode) || strings.EqualFold(cleaned, f.VerifyCode) {
		user := os.Getenv("USER")
		if user == "" {
			user = "operator"
		}
		appr := AuthApproval{
			AuthID:     f.AuthID,
			VerifyCode: f.VerifyCode,
			AuthCode:   f.AuthCode,
			Token:      "intl_" + randomHex(16),
			Operator:   user,
			Agent:      f.Agent,
			ApprovedAt: time.Now().UTC().Format(time.RFC3339),
		}
		f.approved = &appr
		return &appr, true
	}
	return nil, false
}

func (f *BrowserAuthFlow) handleStatus(w http.ResponseWriter, r *http.Request) {
	f.mu.Lock()
	defer f.mu.Unlock()
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"auth_id":  f.AuthID,
		"approved": f.approved != nil,
	})
}

func (f *BrowserAuthFlow) handleAuthorize(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var body struct {
		AuthID     string `json:"auth_id"`
		VerifyCode string `json:"verify_code"`
		Operator   string `json:"operator"`
		APIKey     string `json:"api_key"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		http.Error(w, "invalid json", http.StatusBadRequest)
		return
	}
	if body.AuthID != f.AuthID || !strings.EqualFold(strings.TrimSpace(body.VerifyCode), f.VerifyCode) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusForbidden)
		_ = json.NewEncoder(w).Encode(map[string]string{"error": "Verification code does not match terminal."})
		return
	}
	op := strings.TrimSpace(body.Operator)
	if op == "" {
		op = os.Getenv("USER")
		if op == "" {
			op = "operator"
		}
	}
	appr := AuthApproval{
		AuthID:     f.AuthID,
		VerifyCode: f.VerifyCode,
		AuthCode:   f.AuthCode,
		Token:      "intl_" + randomHex(16),
		Operator:   op,
		Agent:      f.Agent,
		APIKey:     strings.TrimSpace(body.APIKey),
		ApprovedAt: time.Now().UTC().Format(time.RFC3339),
	}

	f.mu.Lock()
	if f.approved == nil {
		f.approved = &appr
		select {
		case f.doneCh <- appr:
		default:
		}
	}
	f.mu.Unlock()

	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"ok":          true,
		"auth_id":     appr.AuthID,
		"auth_code":   appr.AuthCode,
		"operator":    appr.Operator,
		"approved_at": appr.ApprovedAt,
	})
}

func (f *BrowserAuthFlow) handlePage(w http.ResponseWriter, r *http.Request) {
	defaultUser := os.Getenv("USER")
	if defaultUser == "" {
		defaultUser = "operator"
	}
	pubShort := f.PublicKey
	if len(pubShort) > 28 {
		pubShort = pubShort[:28] + "..."
	}
	if pubShort == "" {
		pubShort = "auto-generated ed25519"
	}

	page := fmt.Sprintf(`<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Interleave · Authorize Terminal</title>
<style>
  :root {
    --bg: #111518;
    --card: #181e22;
    --line: #29333a;
    --fg: #eef3f0;
    --muted: #8c9aa1;
    --brand: #87d787;
    --brand-dim: rgba(135, 215, 135, 0.14);
    --amber: #e2b86b;
    --mono: ui-monospace, "SF Mono", Menlo, monospace;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; display: grid; place-items: center;
    background: radial-gradient(90%% 70%% at 50%% 0%%, #1b2522 0%%, var(--bg) 62%%);
    color: var(--fg); font-family: system-ui, -apple-system, sans-serif; padding: 20px;
  }
  .card {
    width: 100%%; max-width: 520px; background: var(--card);
    border: 1px solid var(--line); border-radius: 18px; padding: 28px;
    box-shadow: 0 24px 60px rgba(0,0,0,0.45);
  }
  .kicker { font: 700 11px/1 var(--mono); letter-spacing: 0.18em; color: var(--brand); text-transform: uppercase; }
  h1 { margin: 10px 0 6px; font-size: 24px; font-weight: 650; }
  .sub { margin: 0 0 20px; color: var(--muted); font-size: 14px; line-height: 1.45; }
  .meta {
    display: grid; grid-template-columns: 112px 1fr; gap: 8px 12px;
    padding: 14px 16px; border-radius: 12px; background: #12171a;
    border: 1px solid var(--line); font-family: var(--mono); font-size: 12px; margin-bottom: 18px;
  }
  .meta span { color: var(--muted); }
  .meta b { color: var(--fg); word-break: break-all; font-weight: 500; }
  .code-pill {
    display: inline-block; padding: 3px 9px; border-radius: 7px;
    background: var(--brand-dim); color: var(--brand); font-weight: 700; letter-spacing: 0.08em;
  }
  label { display: block; font-size: 12px; color: var(--muted); margin: 12px 0 6px; font-weight: 600; }
  input {
    width: 100%%; padding: 11px 13px; border-radius: 10px;
    border: 1px solid var(--line); background: #101417; color: var(--fg);
    font-family: var(--mono); font-size: 13px; outline: none;
  }
  input:focus { border-color: var(--brand); }
  .btn {
    width: 100%%; margin-top: 18px; padding: 12px 16px; border: 0; border-radius: 11px;
    background: var(--brand); color: #0e1711; font: 700 14px/1 system-ui; cursor: pointer;
  }
  .btn:hover { filter: brightness(1.06); }
  .btn:disabled { opacity: 0.55; cursor: default; }
  .err { margin-top: 10px; color: #f08a98; font-size: 13px; display: none; }
  .done {
    display: none; margin-top: 16px; padding: 16px; border-radius: 12px;
    background: var(--brand-dim); border: 1px solid rgba(135,215,135,0.45);
  }
  .done h2 { margin: 0 0 6px; font-size: 16px; color: var(--brand); }
  .done p { margin: 0 0 12px; font-size: 13px; color: var(--fg); }
  .copy-row {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 10px 12px; border-radius: 9px; background: #101417;
    border: 1px solid var(--line); font-family: var(--mono); font-size: 13px;
  }
  .copy-btn {
    border: 1px solid var(--brand); background: transparent; color: var(--brand);
    padding: 6px 12px; border-radius: 8px; font: 600 12px/1 var(--mono); cursor: pointer;
  }
</style>
</head>
<body>
  <div class="card">
    <div class="kicker">Interleave · Terminal Authentication</div>
    <h1>Authorize %s</h1>
    <p class="sub">Confirm the verification code shown in your terminal to authenticate your coding agent session with signed Runoscope recording.</p>

    <div class="meta">
      <span>Auth ID</span><b>%s</b>
      <span>Verify Code</span><b><span class="code-pill">%s</span></b>
      <span>Provider</span><b>%s (%s)</b>
      <span>Workspace</span><b>%s</b>
      <span>Signer Key</span><b>ed25519:%s</b>
    </div>

    <form id="auth-form">
      <label for="verify">Verification Code (confirm it matches terminal)</label>
      <input id="verify" value="%s" required />

      <label for="operator">Operator Name / Email</label>
      <input id="operator" value="%s" placeholder="you@domain.com" required />

      <label for="apikey">Optional Provider API Key (%s — leave blank to use local %s session)</label>
      <input id="apikey" type="password" placeholder="Optional %s..." autocomplete="off" />

      <button class="btn" id="submit-btn" type="submit">Authorize Terminal Session</button>
      <div class="err" id="err"></div>
    </form>

    <div class="done" id="done">
      <h2>✓ Terminal Authenticated</h2>
      <p>Your Interleave terminal session is now authorized and connected to <b>%s</b>. You can return to your terminal — or copy the authorization code below:</p>
      <div class="copy-row">
        <code id="auth-code-val"></code>
        <button type="button" class="copy-btn" id="copy-btn">Copy Code</button>
      </div>
    </div>
  </div>

<script>
const form = document.getElementById('auth-form');
const errEl = document.getElementById('err');
const doneEl = document.getElementById('done');
const btn = document.getElementById('submit-btn');
const codeVal = document.getElementById('auth-code-val');
const copyBtn = document.getElementById('copy-btn');

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  errEl.style.display = 'none';
  btn.disabled = true;
  btn.textContent = 'Authorizing...';
  try {
    const res = await fetch('/api/authorize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        auth_id: %q,
        verify_code: document.getElementById('verify').value,
        operator: document.getElementById('operator').value,
        api_key: document.getElementById('apikey').value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Authorization failed');
    form.style.display = 'none';
    codeVal.textContent = data.auth_code;
    doneEl.style.display = 'block';
  } catch (err) {
    errEl.textContent = err.message;
    errEl.style.display = 'block';
    btn.disabled = false;
    btn.textContent = 'Authorize Terminal Session';
  }
});

copyBtn.addEventListener('click', async () => {
  await navigator.clipboard.writeText(codeVal.textContent);
  copyBtn.textContent = 'Copied!';
  setTimeout(() => (copyBtn.textContent = 'Copy Code'), 1500);
});
</script>
</body>
</html>`,
		html.EscapeString(f.Agent.Name),
		html.EscapeString(f.AuthID),
		html.EscapeString(f.VerifyCode),
		html.EscapeString(f.Agent.Name),
		html.EscapeString(f.Agent.Command),
		html.EscapeString(f.Workspace),
		html.EscapeString(pubShort),
		html.EscapeString(f.VerifyCode),
		html.EscapeString(defaultUser),
		html.EscapeString(f.Agent.EnvKey),
		html.EscapeString(f.Agent.Name),
		html.EscapeString(f.Agent.EnvKey),
		html.EscapeString(f.Agent.Name),
		f.AuthID,
	)

	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	_, _ = w.Write([]byte(page))
}
