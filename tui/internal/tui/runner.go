package tui

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

type AgentEntry struct {
	Name          string
	Command       string
	NpmPackage    string   // npx fallback if binary isn't installed globally
	LoginArgs     []string // args for native CLI / browser login
	NoBrowserArgs []string // fallback args if browser/privacy blocks redirect
	EnvKey        string   // primary API key env var for this agent
	Available     bool
	Path          string
	Authed        bool
	AuthSource    string // "oauth", "cli", "api key", or ""
}

type AuthProfile struct {
	AuthID     string `json:"auth_id"`
	VerifyCode string `json:"verify_code"`
	Operator   string `json:"operator"`
	Token      string `json:"token"`
	Agent      string `json:"agent"`
	Command    string `json:"command"`
	Workspace  string `json:"workspace"`
	PublicKey  string `json:"public_key"`
	AuthSource string `json:"auth_source"`
	SignedInAt string `json:"signed_in_at"`
}

type LogEntry struct {
	Seq       int
	Timestamp string
	Kind      string
	Text      string
}

type RiskDetail struct {
	Seq      int
	Kind     string
	Severity string
	Rule     string
	Message  string
}

type SessionRecord struct {
	ID             string
	TracePath      string
	ReceiptPath    string
	StartedAt      string
	Agent          string
	Command        string
	Workspace      string
	Events         int
	Risks          int
	RiskDetails    []RiskDetail
	ExitCode       int
	HasExit        bool
	HashChainValid bool
	Signed         bool
	ChangedFiles   []string
	Diff           string
	FinalHash      string
	Logs           []LogEntry
}

func knownAgents(homeDir string) []AgentEntry {
	secrets := loadSecrets(homeDir)
	specs := []struct {
		name          string
		cmd           string
		npmPkg        string
		loginArgs     []string
		noBrowserArgs []string
		envKey        string
	}{
		{"Antigravity", "agy", "", []string{"login"}, []string{"login", "--no-browser"}, "GEMINI_API_KEY"},
		{"Gemini CLI", "gemini", "@google/gemini-cli", nil, nil, "GEMINI_API_KEY"},
		{"Codex", "codex", "@openai/codex", []string{"login"}, []string{"login", "--device-auth"}, "OPENAI_API_KEY"},
		{"Claude Code", "claude", "@anthropic-ai/claude-code", nil, nil, "ANTHROPIC_API_KEY"},
		{"OpenCode", "opencode", "opencode-ai", []string{"auth", "login"}, nil, "OPENAI_API_KEY"},
		{"Aider", "aider", "", nil, nil, "OPENAI_API_KEY"},
		{"Goose", "goose", "", []string{"configure"}, nil, "OPENAI_API_KEY"},
		{"Cline", "cline", "", []string{"auth"}, nil, "ANTHROPIC_API_KEY"},
		{"Cursor", "cursor-agent", "", []string{"login"}, nil, "OPENAI_API_KEY"},
	}

	out := make([]AgentEntry, 0, len(specs))
	for _, s := range specs {
		p, err := exec.LookPath(s.cmd)
		avail := err == nil && p != ""
		authed, source := checkAgentAuth(s.cmd, s.envKey, secrets)
		out = append(out, AgentEntry{
			Name:          s.name,
			Command:       s.cmd,
			NpmPackage:    s.npmPkg,
			LoginArgs:     s.loginArgs,
			NoBrowserArgs: s.noBrowserArgs,
			EnvKey:        s.envKey,
			Available:     avail,
			Path:          p,
			Authed:        authed,
			AuthSource:    source,
		})
	}
	return out
}

func fileNonEmpty(path string) bool {
	st, err := os.Stat(path)
	return err == nil && !st.IsDir() && st.Size() > 2
}

// checkAgentAuth checks official CLI status commands and standard config files
// without poking macOS Keychain directly (preventing privacy permission dialogs).
func checkAgentAuth(cmd, envKey string, secrets map[string]string) (bool, string) {
	userHome, _ := os.UserHomeDir()

	switch cmd {
	case "agy":
		if p, err := exec.LookPath("agy"); err == nil && p != "" {
			if err := exec.Command(p, "login", "--status").Run(); err == nil {
				return true, "antigravity"
			}
		}
		if userHome != "" && fileNonEmpty(filepath.Join(userHome, ".gemini", "antigravity-unified-session")) {
			return true, "antigravity"
		}
	case "gemini":
		if userHome != "" {
			if fileNonEmpty(filepath.Join(userHome, ".gemini", "oauth_creds.json")) ||
				fileNonEmpty(filepath.Join(userHome, ".gemini", "google_accounts.json")) {
				return true, "oauth"
			}
			if b, err := os.ReadFile(filepath.Join(userHome, ".gemini", "settings.json")); err == nil {
				if strings.Contains(string(b), "oauth-personal") || strings.Contains(string(b), "gemini-api-key") {
					return true, "oauth"
				}
			}
		}
	case "codex":
		if userHome != "" && fileNonEmpty(filepath.Join(userHome, ".codex", "auth.json")) {
			return true, "oauth"
		}
		if p, err := exec.LookPath("codex"); err == nil && p != "" {
			if out, err := exec.Command(p, "login", "status").CombinedOutput(); err == nil {
				if strings.Contains(strings.ToLower(string(out)), "logged in") {
					return true, "oauth"
				}
			}
		}
	case "claude":
		if userHome != "" {
			if fileNonEmpty(filepath.Join(userHome, ".claude", ".credentials.json")) {
				return true, "oauth"
			}
			if b, err := os.ReadFile(filepath.Join(userHome, ".claude.json")); err == nil {
				if strings.Contains(string(b), "oauthAccount") {
					return true, "oauth"
				}
			}
		}
	case "opencode":
		if userHome != "" && fileNonEmpty(filepath.Join(userHome, ".local", "share", "opencode", "auth.json")) {
			return true, "oauth"
		}
	case "goose":
		if userHome != "" && (fileNonEmpty(filepath.Join(userHome, ".config", "goose", "config.yaml")) ||
			fileNonEmpty(filepath.Join(userHome, ".config", "goose", "profiles.yaml"))) {
			return true, "config"
		}
	case "cursor-agent":
		if userHome != "" && fileNonEmpty(filepath.Join(userHome, ".cursor", "cli-config.json")) {
			return true, "oauth"
		}
	}

	if envKey != "" {
		if strings.TrimSpace(secrets[envKey]) != "" {
			return true, "api key"
		}
		if strings.TrimSpace(os.Getenv(envKey)) != "" {
			return true, "env key"
		}
		if (cmd == "gemini" || cmd == "agy") &&
			(strings.TrimSpace(os.Getenv("GOOGLE_API_KEY")) != "" || strings.TrimSpace(secrets["GOOGLE_API_KEY"]) != "") {
			return true, "api key"
		}
	}

	return false, ""
}

func resolveAgentCommand(ag AgentEntry, extraArgs ...string) ([]string, error) {
	if ag.Available {
		return append([]string{ag.Command}, extraArgs...), nil
	}
	if ag.NpmPackage != "" {
		if _, err := exec.LookPath("npx"); err == nil {
			base := []string{"npx", "-y", ag.NpmPackage}
			return append(base, extraArgs...), nil
		}
		return nil, fmt.Errorf("%s not installed and npx not found on PATH", ag.Command)
	}
	return nil, fmt.Errorf("%s is not installed on PATH", ag.Command)
}

func resolveAgentAuthCommand(ag AgentEntry, noBrowser bool) ([]string, error) {
	args := ag.LoginArgs
	if noBrowser && len(ag.NoBrowserArgs) > 0 {
		args = ag.NoBrowserArgs
	}
	return resolveAgentCommand(ag, args...)
}

// buildPromptCommand turns a natural user prompt into the non-interactive CLI
// invocation for the connected coding agent so Interleave can stream output
// inside the TUI while Runoscope records every event, diff, and hash.
func buildPromptCommand(ag AgentEntry, prompt string, continueConv bool) ([]string, error) {
	switch ag.Command {
	case "agy":
		// `text` is already agy's default output format; omitting `--output-format`
		// avoids matching Runoscope's Windows `\bformat\b` preflight rule.
		args := []string{"-p", prompt, "--mode", "auto", "--dangerously-skip-permissions"}
		if continueConv {
			args = append([]string{"--continue"}, args...)
		}
		return resolveAgentCommand(ag, args...)
	case "gemini":
		return resolveAgentCommand(ag, "-p", prompt)
	case "codex":
		return resolveAgentCommand(ag, "exec", "--full-auto", prompt)
	case "claude":
		args := []string{"-p", prompt, "--permission-mode", "acceptEdits"}
		if continueConv {
			args = append([]string{"--continue"}, args...)
		}
		return resolveAgentCommand(ag, args...)
	default:
		return resolveAgentCommand(ag, prompt)
	}
}

func loadSecrets(homeDir string) map[string]string {
	out := map[string]string{}
	data, err := os.ReadFile(filepath.Join(homeDir, "secrets.json"))
	if err != nil {
		return out
	}
	_ = json.Unmarshal(data, &out)
	return out
}

func saveSecret(homeDir, envKey, value string) error {
	if err := os.MkdirAll(homeDir, 0o700); err != nil {
		return err
	}
	secrets := loadSecrets(homeDir)
	secrets[envKey] = strings.TrimSpace(value)
	data, err := json.MarshalIndent(secrets, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(homeDir, "secrets.json"), append(data, '\n'), 0o600)
}

func buildChildEnv(homeDir string) []string {
	env := os.Environ()
	for k, v := range loadSecrets(homeDir) {
		if k != "" && v != "" {
			env = append(env, k+"="+v)
		}
	}
	return env
}

func interleaveHome(cwd string) string {
	if env := os.Getenv("INTERLEAVE_HOME"); env != "" {
		_ = os.MkdirAll(env, 0o700)
		return env
	}
	if home, err := os.UserHomeDir(); err == nil && home != "" {
		dir := filepath.Join(home, ".interleave")
		if err := os.MkdirAll(dir, 0o700); err == nil {
			return dir
		}
	}
	fallback := filepath.Join(cwd, ".interleave")
	_ = os.MkdirAll(fallback, 0o700)
	return fallback
}

func findRunoscope(cwd string) string {
	if env := os.Getenv("INTERLEAVE_RUNOSCOPE"); env != "" {
		if _, err := os.Stat(env); err == nil {
			return env
		}
	}
	exe, _ := os.Executable()
	exeDir := filepath.Dir(exe)
	candidates := []string{
		filepath.Join(cwd, "engine", "target", "release", "runoscope"),
		filepath.Join(cwd, "engine", "target", "debug", "runoscope"),
		filepath.Join(exeDir, "..", "..", "engine", "target", "release", "runoscope"),
		filepath.Join(exeDir, "..", "..", "engine", "target", "debug", "runoscope"),
		filepath.Join(exeDir, "..", "engine", "target", "release", "runoscope"),
		filepath.Join(exeDir, "..", "engine", "target", "debug", "runoscope"),
	}
	for _, c := range candidates {
		if abs, err := filepath.Abs(c); err == nil {
			if st, err := os.Stat(abs); err == nil && !st.IsDir() {
				return abs
			}
		}
	}
	if p, err := exec.LookPath("runoscope"); err == nil {
		return p
	}
	return ""
}

func ensureSigningKeys(homeDir, runoscopeBin string) (privPath, pubPath, pubHex string) {
	privPath = filepath.Join(homeDir, "signer.ed25519")
	pubPath = filepath.Join(homeDir, "signer.pub")
	if b, err := os.ReadFile(pubPath); err == nil {
		if _, err2 := os.Stat(privPath); err2 == nil {
			return privPath, pubPath, strings.TrimSpace(string(b))
		}
	}
	if runoscopeBin == "" {
		return privPath, pubPath, ""
	}
	cmd := exec.Command(runoscopeBin, "receipt", "keygen",
		"--private-key", privPath,
		"--public-key", pubPath,
		"--force",
	)
	_ = cmd.Run()
	if b, err := os.ReadFile(pubPath); err == nil {
		return privPath, pubPath, strings.TrimSpace(string(b))
	}
	return privPath, pubPath, ""
}

func loadProfile(homeDir string) *AuthProfile {
	p := filepath.Join(homeDir, "profile.json")
	data, err := os.ReadFile(p)
	if err != nil {
		return nil
	}
	var prof AuthProfile
	if err := json.Unmarshal(data, &prof); err != nil || prof.Agent == "" {
		return nil
	}
	return &prof
}

func saveProfile(homeDir string, prof *AuthProfile) error {
	if err := os.MkdirAll(homeDir, 0o700); err != nil {
		return err
	}
	data, err := json.MarshalIndent(prof, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(homeDir, "profile.json"), append(data, '\n'), 0o600)
}

func splitCommand(line string) []string {
	var args []string
	var cur strings.Builder
	var quote byte
	escaped := false

	for i := 0; i < len(line); i++ {
		c := line[i]
		if escaped {
			cur.WriteByte(c)
			escaped = false
			continue
		}
		if c == '\\' && quote != '\'' {
			escaped = true
			continue
		}
		if quote != 0 {
			if c == quote {
				quote = 0
			} else {
				cur.WriteByte(c)
			}
			continue
		}
		if c == '\'' || c == '"' {
			quote = c
			continue
		}
		if c == ' ' || c == '\t' {
			if cur.Len() > 0 {
				args = append(args, cur.String())
				cur.Reset()
			}
			continue
		}
		cur.WriteByte(c)
	}
	if cur.Len() > 0 {
		args = append(args, cur.String())
	}
	return args
}

func newTracePaths(homeDir string) (tracePath, receiptPath string) {
	runsDir := filepath.Join(homeDir, "runs")
	_ = os.MkdirAll(runsDir, 0o700)
	stamp := time.Now().UTC().Format("20060102-150405") + "-" + randomHex(2)
	base := filepath.Join(runsDir, "session-"+stamp)
	return base + ".runo.jsonl", base + ".receipt.json"
}

func finalizeTrace(runoscopeBin, homeDir, tracePath, receiptPath string) (*SessionRecord, error) {
	if _, err := os.Stat(tracePath); err != nil {
		return nil, err
	}
	if runoscopeBin != "" {
		priv, _, _ := ensureSigningKeys(homeDir, runoscopeBin)
		if _, err := os.Stat(priv); err == nil {
			_ = exec.Command(runoscopeBin, "receipt", "create", tracePath,
				"--private-key", priv, "-o", receiptPath).Run()
		}
	}
	rec, err := loadSessionFile(runoscopeBin, tracePath)
	if err != nil {
		return nil, err
	}
	_, _ = SealSessionToLedger(homeDir, "", rec)
	return rec, nil
}

func loadAllSessions(homeDir, runoscopeBin string) []SessionRecord {
	runsDir := filepath.Join(homeDir, "runs")
	entries, err := os.ReadDir(runsDir)
	if err != nil {
		return nil
	}
	var names []string
	for _, e := range entries {
		if !e.IsDir() && strings.HasSuffix(e.Name(), ".runo.jsonl") {
			names = append(names, e.Name())
		}
	}
	sort.Sort(sort.Reverse(sort.StringSlice(names)))

	var out []SessionRecord
	for _, name := range names {
		if len(out) >= 60 {
			break
		}
		rec, err := loadSessionFile(runoscopeBin, filepath.Join(runsDir, name))
		if err == nil && rec != nil {
			out = append(out, *rec)
		}
	}
	return out
}

func loadSessionFile(runoscopeBin, tracePath string) (*SessionRecord, error) {
	f, err := os.Open(tracePath)
	if err != nil {
		return nil, err
	}
	defer f.Close()

	rec := &SessionRecord{
		ID:          strings.TrimSuffix(filepath.Base(tracePath), ".runo.jsonl"),
		TracePath:   tracePath,
		ReceiptPath: strings.TrimSuffix(tracePath, ".runo.jsonl") + ".receipt.json",
		Agent:       "Generic command",
	}
	if _, err := os.Stat(rec.ReceiptPath); err == nil {
		rec.Signed = true
	}

	type rawRisk struct {
		Severity string `json:"severity"`
		Rule     string `json:"rule"`
		Message  string `json:"message"`
		Category string `json:"category"`
	}
	type rawEvent struct {
		Seq       int             `json:"seq"`
		Timestamp string          `json:"timestamp"`
		Kind      string          `json:"kind"`
		Data      json.RawMessage `json:"data"`
		Risks     []rawRisk       `json:"risks"`
		PrevHash  string          `json:"prev_hash"`
		Hash      string          `json:"hash"`
	}

	scanner := bufio.NewScanner(f)
	scanner.Buffer(make([]byte, 0, 64*1024), 4*1024*1024)

	prevHash := "genesis"
	chainOK := true
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}
		var ev rawEvent
		if err := json.Unmarshal([]byte(line), &ev); err != nil {
			chainOK = false
			continue
		}
		if ev.PrevHash != prevHash {
			chainOK = false
		}
		prevHash = ev.Hash
		rec.FinalHash = ev.Hash
		rec.Events++
		rec.Risks += len(ev.Risks)
		for _, rk := range ev.Risks {
			ruleName := rk.Rule
			if ruleName == "" {
				ruleName = rk.Category
			}
			rec.RiskDetails = append(rec.RiskDetails, RiskDetail{
				Seq:      ev.Seq,
				Kind:     ev.Kind,
				Severity: rk.Severity,
				Rule:     ruleName,
				Message:  rk.Message,
			})
		}

		switch ev.Kind {
		case "trace.header":
			var hdr struct {
				StartedAt string   `json:"started_at"`
				Cwd       string   `json:"cwd"`
				RepoRoot  string   `json:"repo_root"`
				Command   []string `json:"command"`
				Agent     struct {
					DisplayName string `json:"display_name"`
				} `json:"agent"`
			}
			if json.Unmarshal(ev.Data, &hdr) == nil {
				rec.StartedAt = hdr.StartedAt
				if hdr.Agent.DisplayName != "" {
					rec.Agent = hdr.Agent.DisplayName
				}
				rec.Command = strings.Join(hdr.Command, " ")
				rec.Workspace = hdr.RepoRoot
				if rec.Workspace == "" {
					rec.Workspace = hdr.Cwd
				}
			}
		case "process.exit":
			var ex struct {
				Code *int `json:"code"`
			}
			if json.Unmarshal(ev.Data, &ex) == nil && ex.Code != nil {
				rec.ExitCode = *ex.Code
				rec.HasExit = true
			}
		case "git.diff":
			var gd struct {
				ChangedFiles []string `json:"changed_files"`
				Diff         string   `json:"diff"`
			}
			if json.Unmarshal(ev.Data, &gd) == nil {
				rec.ChangedFiles = gd.ChangedFiles
				rec.Diff = gd.Diff
			}
		case "process.stdout", "process.stderr", "terminal.output":
			var out struct {
				Line  string `json:"line"`
				Text  string `json:"text"`
				Chunk string `json:"chunk"`
			}
			if json.Unmarshal(ev.Data, &out) == nil {
				txt := out.Line
				if txt == "" {
					txt = out.Text
				}
				if txt == "" {
					txt = out.Chunk
				}
				txt = strings.TrimRight(txt, "\r\n")
				if txt != "" {
					rec.Logs = append(rec.Logs, LogEntry{
						Seq:       ev.Seq,
						Timestamp: ev.Timestamp,
						Kind:      ev.Kind,
						Text:      txt,
					})
				}
			}
		}
	}
	rec.HashChainValid = chainOK && rec.Events > 0
	if rec.StartedAt == "" {
		rec.StartedAt = rec.ID
	}
	return rec, nil
}

func shortClock(ts string) string {
	if i := strings.IndexByte(ts, 'T'); i >= 0 && i+9 <= len(ts) {
		return ts[i+1 : i+9]
	}
	if len(ts) > 15 {
		return ts[:15]
	}
	return ts
}

func fmtSessionStatus(r SessionRecord) string {
	if !r.HashChainValid {
		return "tampered"
	}
	if r.Risks > 0 {
		return fmt.Sprintf("%d risk(s)", r.Risks)
	}
	if r.Signed {
		return "signed"
	}
	return "verified"
}
