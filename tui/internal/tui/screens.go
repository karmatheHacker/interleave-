package tui

import (
	"fmt"
	"path/filepath"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/textinput"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

// -------------------- Login Screen --------------------

type loginModel struct {
	list          listWindow
	editingWS     bool
	wsInput       textinput.Model
	editingKey    bool
	keyAgent      AgentEntry
	keyInput      textinput.Model
	customCmdMode bool
	customInput   textinput.Model
	browserFlow   *BrowserAuthFlow
	codeInput     textinput.Model
}

func newLoginModel(workspace string) loginModel {
	ws := textinput.New()
	ws.Placeholder = "/path/to/external-workspace"
	ws.SetValue(workspace)
	ws.Prompt = "workspace ❯ "
	ws.PromptStyle = styleBrand
	ws.TextStyle = styleFg
	ws.PlaceholderStyle = styleFaint
	ws.Cursor.Style = styleBrand
	ws.Width = 52

	ki := textinput.New()
	ki.Placeholder = "paste API key and press enter..."
	ki.Prompt = "api key ❯ "
	ki.PromptStyle = styleBrand
	ki.TextStyle = styleFg
	ki.PlaceholderStyle = styleFaint
	ki.Cursor.Style = styleBrand
	ki.EchoMode = textinput.EchoPassword
	ki.EchoCharacter = '•'
	ki.Width = 52

	cc := textinput.New()
	cc.Placeholder = "any coding agent binary or command..."
	cc.Prompt = "command ❯ "
	cc.PromptStyle = styleBrand
	cc.TextStyle = styleFg
	cc.PlaceholderStyle = styleFaint
	cc.Cursor.Style = styleBrand
	cc.Width = 52

	ci := textinput.New()
	ci.Placeholder = "paste auth code from browser (or click Authorize in browser)..."
	ci.Prompt = "auth code ❯ "
	ci.PromptStyle = styleBrand
	ci.TextStyle = styleFg
	ci.PlaceholderStyle = styleFaint
	ci.Cursor.Style = styleBrand
	ci.Width = 56

	return loginModel{wsInput: ws, keyInput: ki, customInput: cc, codeInput: ci}
}

func (a *App) loginInputActive() bool {
	return a.login.editingWS || a.login.editingKey || a.login.customCmdMode || a.login.browserFlow != nil
}

func (a *App) closeBrowserFlow() {
	if a.login.browserFlow != nil {
		a.login.browserFlow.Close()
		a.login.browserFlow = nil
	}
	a.login.codeInput.Blur()
	a.login.codeInput.SetValue("")
}

func waitForBrowserAuth(flow *BrowserAuthFlow) tea.Cmd {
	return func() tea.Msg {
		appr, ok := <-flow.doneCh
		if !ok {
			return nil
		}
		return browserAuthDoneMsg{approval: appr}
	}
}

func (a *App) beginBrowserAuth(ag AgentEntry) tea.Cmd {
	a.closeBrowserFlow()
	_, _, pubHex := ensureSigningKeys(a.homeDir, a.runoscopeBin)
	flow, err := startBrowserAuthFlow(ag, a.workspace, pubHex)
	if err != nil {
		a.errText = fmt.Sprintf("could not start auth server: %v", err)
		return nil
	}
	a.login.browserFlow = flow
	a.login.codeInput.SetValue("")
	a.errText = ""
	a.screen = screenLogin
	flow.OpenBrowser()
	return tea.Batch(
		a.login.codeInput.Focus(),
		waitForBrowserAuth(flow),
		a.showToast("opened browser · verify "+flow.VerifyCode, toastOK, toastLong),
	)
}

func (a *App) updateLogin(msg tea.Msg) (tea.Model, tea.Cmd) {
	key, ok := msg.(tea.KeyMsg)

	if a.login.browserFlow != nil {
		if !ok {
			var cmd tea.Cmd
			a.login.codeInput, cmd = a.login.codeInput.Update(msg)
			return a, cmd
		}
		switch key.String() {
		case "esc":
			a.closeBrowserFlow()
			return a, nil
		case "ctrl+o":
			a.login.browserFlow.OpenBrowser()
			return a, a.showToast("re-opened browser auth page", toastOK, toastQuick)
		case "enter":
			raw := strings.TrimSpace(a.login.codeInput.Value())
			if raw == "" {
				return a, nil
			}
			if appr, valid := a.login.browserFlow.VerifyManualCode(raw); valid {
				a.closeBrowserFlow()
				return a, a.completeBrowserLogin(*appr)
			}
			a.errText = "invalid auth code · click Authorize in browser or paste the INTL-AUTH-... code"
			return a, nil
		}
		var cmd tea.Cmd
		a.login.codeInput, cmd = a.login.codeInput.Update(msg)
		return a, cmd
	}

	if !ok {
		if a.login.editingWS {
			var cmd tea.Cmd
			a.login.wsInput, cmd = a.login.wsInput.Update(msg)
			return a, cmd
		}
		if a.login.editingKey {
			var cmd tea.Cmd
			a.login.keyInput, cmd = a.login.keyInput.Update(msg)
			return a, cmd
		}
		if a.login.customCmdMode {
			var cmd tea.Cmd
			a.login.customInput, cmd = a.login.customInput.Update(msg)
			return a, cmd
		}
		return a, nil
	}

	if a.login.editingWS {
		switch key.String() {
		case "enter":
			val := strings.TrimSpace(a.login.wsInput.Value())
			if val != "" {
				if abs, err := filepath.Abs(val); err == nil {
					a.workspace = abs
					a.login.wsInput.SetValue(abs)
				}
			}
			a.login.editingWS = false
			a.login.wsInput.Blur()
			if a.profile != nil {
				a.profile.Workspace = a.workspace
				_ = saveProfile(a.homeDir, a.profile)
			}
			return a, a.showToast("workspace set · "+filepath.Base(a.workspace), toastOK, toastQuick)
		case "esc":
			a.login.editingWS = false
			a.login.wsInput.Blur()
			a.login.wsInput.SetValue(a.workspace)
			return a, nil
		}
		var cmd tea.Cmd
		a.login.wsInput, cmd = a.login.wsInput.Update(msg)
		return a, cmd
	}

	if a.login.editingKey {
		switch key.String() {
		case "enter":
			val := strings.TrimSpace(a.login.keyInput.Value())
			ag := a.login.keyAgent
			a.login.editingKey = false
			a.login.keyInput.Blur()
			a.login.keyInput.SetValue("")
			if val == "" {
				return a, nil
			}
			envKey := ag.EnvKey
			if envKey == "" {
				envKey = "OPENAI_API_KEY"
			}
			if err := saveSecret(a.homeDir, envKey, val); err != nil {
				a.errText = fmt.Sprintf("could not save key: %v", err)
				return a, nil
			}
			a.agents = knownAgents(a.homeDir)
			return a, a.completeLogin(ag.Name, ag.Command, "api key")
		case "esc":
			a.login.editingKey = false
			a.login.keyInput.Blur()
			a.login.keyInput.SetValue("")
			return a, nil
		}
		var cmd tea.Cmd
		a.login.keyInput, cmd = a.login.keyInput.Update(msg)
		return a, cmd
	}

	if a.login.customCmdMode {
		switch key.String() {
		case "enter":
			val := strings.TrimSpace(a.login.customInput.Value())
			a.login.customCmdMode = false
			a.login.customInput.Blur()
			if val != "" {
				return a, a.completeLogin(val, val, "custom")
			}
			return a, nil
		case "esc":
			a.login.customCmdMode = false
			a.login.customInput.Blur()
			return a, nil
		}
		var cmd tea.Cmd
		a.login.customInput, cmd = a.login.customInput.Update(msg)
		return a, cmd
	}

	total := len(a.agents) + 1
	visible := max(4, a.bodyHeight()-8)

	switch key.String() {
	case "esc":
		return a, a.navigate(screenHome)
	case "up", "k":
		a.login.list.move(-1, total, visible)
		return a, nil
	case "down", "j":
		a.login.list.move(1, total, visible)
		return a, nil
	case "w":
		a.login.editingWS = true
		a.login.wsInput.SetValue(a.workspace)
		return a, a.login.wsInput.Focus()
	case "a":
		if a.login.list.cursor < len(a.agents) {
			ag := a.agents[a.login.list.cursor]
			a.login.editingKey = true
			a.login.keyAgent = ag
			a.login.keyInput.SetValue("")
			a.login.keyInput.Prompt = ag.EnvKey + " ❯ "
			return a, a.login.keyInput.Focus()
		}
		return a, nil
	case "c":
		if a.login.list.cursor < len(a.agents) {
			ag := a.agents[a.login.list.cursor]
			cmdSlice, err := resolveAgentAuthCommand(ag, false)
			if err != nil {
				a.errText = err.Error()
				return a, nil
			}
			return a, a.execDirectAuth(ag, cmdSlice)
		}
		return a, nil
	case "n":
		if a.login.list.cursor < len(a.agents) {
			ag := a.agents[a.login.list.cursor]
			cmdSlice, err := resolveAgentAuthCommand(ag, true)
			if err != nil {
				a.errText = err.Error()
				return a, nil
			}
			return a, a.execDirectAuth(ag, cmdSlice)
		}
		return a, nil
	case "i":
		if a.login.list.cursor < len(a.agents) {
			ag := a.agents[a.login.list.cursor]
			if ag.NpmPackage == "" {
				a.errText = fmt.Sprintf("%s is not an npm package · install it from its docs", ag.Name)
				return a, nil
			}
			return a, a.execInstallAgent(ag)
		}
		return a, nil
	case "x":
		if a.login.list.cursor < len(a.agents) && a.agents[a.login.list.cursor].Command == "agy" {
			return a.dispatchSlashCommand("/agy-logout")
		}
		return a.dispatchSlashCommand("/logout")
	case "enter":
		a.errText = ""
		if a.login.list.cursor == len(a.agents) {
			a.login.customCmdMode = true
			a.login.customInput.SetValue("")
			return a, a.login.customInput.Focus()
		}
		ag := a.agents[a.login.list.cursor]
		// For Antigravity: if not yet signed in to the real `agy` CLI account,
		// run real `agy login` first; otherwise launch Interleave Browser Auth ID flow.
		if ag.Command == "agy" && ag.Available && !ag.Authed {
			return a, a.execDirectAuth(ag, []string{"agy", "login"})
		}
		return a, a.beginBrowserAuth(ag)
	}
	return a, nil
}

func (a *App) completeBrowserLogin(appr AuthApproval) tea.Cmd {
	if appr.APIKey != "" && appr.Agent.EnvKey != "" {
		_ = saveSecret(a.homeDir, appr.Agent.EnvKey, appr.APIKey)
	}
	a.agents = knownAgents(a.homeDir)
	_, _, pubHex := ensureSigningKeys(a.homeDir, a.runoscopeBin)
	src := "browser oauth"
	if appr.APIKey != "" {
		src = "browser + api key"
	}
	prof := &AuthProfile{
		AuthID:     appr.AuthID,
		VerifyCode: appr.VerifyCode,
		Operator:   appr.Operator,
		Token:      appr.Token,
		Agent:      appr.Agent.Name,
		Command:    appr.Agent.Command,
		Workspace:  a.workspace,
		PublicKey:  pubHex,
		AuthSource: src,
		SignedInAt: appr.ApprovedAt,
	}
	a.profile = prof
	_ = saveProfile(a.homeDir, prof)
	a.errText = ""
	a.chat.turnSeq = 0
	a.screen = screenPrompt
	return tea.Batch(
		a.chat.input.Focus(),
		a.showToast(fmt.Sprintf("authenticated · %s · %s", appr.Agent.Name, appr.AuthID), toastOK, toastLong),
	)
}

func (a *App) completeLogin(agentName, command, authSource string) tea.Cmd {
	_, _, pubHex := ensureSigningKeys(a.homeDir, a.runoscopeBin)
	op := "operator"
	if a.profile != nil && a.profile.Operator != "" {
		op = a.profile.Operator
	}
	prof := &AuthProfile{
		AuthID:     "auth_" + randomHex(8),
		VerifyCode: randomVerifyCode(),
		Operator:   op,
		Token:      "intl_" + randomHex(16),
		Agent:      agentName,
		Command:    command,
		Workspace:  a.workspace,
		PublicKey:  pubHex,
		AuthSource: authSource,
		SignedInAt: time.Now().UTC().Format(time.RFC3339),
	}
	a.profile = prof
	_ = saveProfile(a.homeDir, prof)
	a.errText = ""
	a.chat.turnSeq = 0
	a.screen = screenPrompt
	label := "connected · " + agentName
	if authSource != "" {
		label += " (" + authSource + ")"
	}
	return tea.Batch(
		a.chat.input.Focus(),
		a.showToast(label, toastOK, toastLong),
	)
}

func (a *App) viewLogin() string {
	w := a.contentWidth()
	var lines []string

	if a.login.browserFlow != nil {
		f := a.login.browserFlow
		lines = append(lines, styleTitle.Render("browser authentication · "+strings.ToLower(f.Agent.Name)))
		lines = append(lines, styleDim.Render("approve in your browser — or copy the authorization code from the browser and paste it below"))
		lines = append(lines, "")
		lines = append(lines, styleDim.Render("auth id       ")+styleFgBold.Render(f.AuthID))
		lines = append(lines, styleDim.Render("verify code   ")+styleBrand.Render(f.VerifyCode))
		lines = append(lines, styleDim.Render("browser url   ")+styleStateTag.Render(f.URL))
		lines = append(lines, styleDim.Render("provider      ")+styleFg.Render(f.Agent.Name+" ("+f.Agent.Command+")"))
		if f.PublicKey != "" {
			lines = append(lines, styleDim.Render("signer key    ")+styleOK.Render("ed25519:"+truncate(f.PublicKey, 28)))
		}
		lines = append(lines, "")
		a.login.codeInput.Width = max(16, min(62, w-16))
		box := lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderForeground(colBrand).
			Padding(0, 1).
			Width(max(20, min(68, w-2))).
			Render(a.login.codeInput.View())
		lines = append(lines, box)
		lines = append(lines, styleFaint.Render("waiting for browser approval · or paste INTL-AUTH-... code and press enter"))
		help := hints(
			hint("enter", "verify code"),
			hint("^o", "re-open browser"),
			hint("esc", "cancel"),
		)
		return a.chrome("browser auth", strings.Join(lines, "\n"), help)
	}

	lines = append(lines, styleTitle.Render("authenticate coding agent"))
	lines = append(lines, styleDim.Render("press enter for browser oauth · c for native cli login · a for api key"))
	lines = append(lines, "")

	wsLine := styleDim.Render("workspace  ") + styleFg.Render(truncate(a.workspace, max(10, w-14)))
	if a.login.editingWS {
		wsLine = lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderForeground(colBrand).
			Padding(0, 1).
			Render(a.login.wsInput.View())
	}
	lines = append(lines, wsLine)

	if a.profile != nil && a.profile.AuthID != "" {
		lines = append(lines, styleDim.Render("auth id    ")+styleOK.Render(a.profile.AuthID+" · "+a.profile.Operator+" · ed25519:"+truncate(a.profile.PublicKey, 16)))
	} else if a.profile != nil && a.profile.PublicKey != "" {
		lines = append(lines, styleDim.Render("signer key ")+styleOK.Render("ed25519:"+truncate(a.profile.PublicKey, 24)))
	} else {
		lines = append(lines, styleDim.Render("signer key ")+styleFaint.Render("auto-generated on sign-in"))
	}
	lines = append(lines, "")

	if a.login.editingKey {
		lines = append(lines, styleFgBold.Render("API key authentication · "+a.login.keyAgent.Name))
		box := lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderForeground(colBrand).
			Padding(0, 1).
			Render(a.login.keyInput.View())
		lines = append(lines, box)
		lines = append(lines, styleFaint.Render("saved locally with 0600 permissions · enter save   esc cancel"))
	} else if a.login.customCmdMode {
		box := lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderForeground(colBrand).
			Padding(0, 1).
			Render(a.login.customInput.View())
		lines = append(lines, box)
		lines = append(lines, styleFaint.Render("enter confirm   esc cancel"))
	} else {
		colHeader := " " + styleFaint.Render(padRight("  agent", 18)+" "+padRight("auth status", 24)+" "+"launch method")
		lines = append(lines, colHeader)
		visible := max(4, a.bodyHeight()-8)
		total := len(a.agents) + 1
		listStr := renderWindow(&a.login.list, total, visible, w, func(i int, selected bool) string {
			if i == len(a.agents) {
				return " " + styleBrand.Render("+") + " " + padRight("Custom agent", 15) + " " + padRight("custom cli", 24) + " " + styleDim.Render("bind any command")
			}
			ag := a.agents[i]
			dot := styleFaint.Render("○")
			authCol := styleFaint.Render("not signed in")
			if ag.Authed {
				dot = styleDotGood.Render("●")
				authCol = styleOK.Render("authenticated · " + ag.AuthSource)
			} else if a.profile != nil && a.profile.Command == ag.Command && a.profile.AuthID != "" {
				dot = styleDotGood.Render("●")
				authCol = styleOK.Render("verified · " + a.profile.AuthSource)
			}
			method := styleFaint.Render("install required / api key")
			if ag.Available {
				method = styleDim.Render("installed · " + ag.Command)
			} else if ag.NpmPackage != "" {
				method = styleDim.Render("npx -y " + ag.NpmPackage)
			}
			if a.profile != nil && a.profile.Command == ag.Command {
				method = styleBrand.Render("active · ") + method
			}
			return " " + dot + " " + padRight(ag.Name, 15) + " " + padRight(authCol, 24) + " " + truncate(method, max(10, w-46))
		})
		lines = append(lines, listStr)
	}

	help := hints(
		hint("enter", "login"),
		hint("c", "cli auth"),
		hint("a", "api key"),
		hint("x", "logout"),
		hint("w", "workspace"),
		hint("esc", "home"),
	)
	return a.chrome("login", strings.Join(lines, "\n"), help)
}

// -------------------- Agents Screen --------------------

func (a *App) updateAgents(msg tea.Msg) (tea.Model, tea.Cmd) {
	key, ok := msg.(tea.KeyMsg)
	if !ok {
		return a, nil
	}
	visible := max(4, a.bodyHeight()-5)
	switch key.String() {
	case "esc":
		return a, a.navigate(screenHome)
	case "up", "k":
		a.agentsWin.move(-1, len(a.agents), visible)
		return a, nil
	case "down", "j":
		a.agentsWin.move(1, len(a.agents), visible)
		return a, nil
	case "r":
		a.agents = knownAgents(a.homeDir)
		return a, a.showToast("refreshed agents & auth", toastOK, toastQuick)
	case "l":
		if len(a.agents) > 0 {
			return a, a.beginBrowserAuth(a.agents[a.agentsWin.cursor])
		}
	case "enter":
		if len(a.agents) > 0 {
			ag := a.agents[a.agentsWin.cursor]
			cmdSlice, err := resolveAgentCommand(ag)
			if err != nil {
				a.errText = err.Error()
				return a, nil
			}
			return a, a.execWrapped(cmdSlice)
		}
	}
	return a, nil
}

func (a *App) viewAgents() string {
	w := a.contentWidth()
	var lines []string
	lines = append(lines, styleTitle.Render("coding agents"))
	lines = append(lines, styleDim.Render("enter launches interactive cli wrapped in runoscope · l authenticates in browser"))
	lines = append(lines, "")
	lines = append(lines, " "+styleFaint.Render(padRight("  agent", 18)+" "+padRight("auth", 24)+" "+"runner"))

	visible := max(4, a.bodyHeight()-len(lines)-1)
	listStr := renderWindow(&a.agentsWin, len(a.agents), visible, w, func(i int, selected bool) string {
		ag := a.agents[i]
		dot := styleFaint.Render("○")
		authCol := styleFaint.Render("sign in")
		if ag.Authed {
			dot = styleDotGood.Render("●")
			authCol = styleOK.Render("authenticated · " + ag.AuthSource)
		} else if a.profile != nil && a.profile.Command == ag.Command && a.profile.AuthID != "" {
			dot = styleDotGood.Render("●")
			authCol = styleOK.Render("verified · " + a.profile.AuthSource)
		} else if ag.Available || ag.NpmPackage != "" {
			dot = styleDotMid.Render("●")
		}
		loc := styleFaint.Render("not installed")
		if ag.Available {
			loc = styleDim.Render(truncate(ag.Path, max(8, w-46)))
		} else if ag.NpmPackage != "" {
			loc = styleDim.Render("npx -y " + ag.NpmPackage)
		}
		return " " + dot + " " + padRight(ag.Name, 15) + " " + padRight(authCol, 24) + " " + loc
	})
	lines = append(lines, listStr)

	help := hints(
		hint("enter", "launch cli"),
		hint("l", "browser login"),
		hint("r", "refresh"),
		hint("esc", "home"),
	)
	return a.chrome("agents", strings.Join(lines, "\n"), help)
}

// -------------------- Sessions Screen --------------------

func (a *App) updateSessions(msg tea.Msg) (tea.Model, tea.Cmd) {
	key, ok := msg.(tea.KeyMsg)
	if !ok {
		return a, nil
	}
	visible := max(4, a.bodyHeight()-5)
	switch key.String() {
	case "esc":
		return a, a.navigate(screenHome)
	case "up", "k":
		a.sessionsWin.move(-1, len(a.sessions), visible)
		return a, nil
	case "down", "j":
		a.sessionsWin.move(1, len(a.sessions), visible)
		return a, nil
	case "r":
		a.sessions = loadAllSessions(a.homeDir, a.runoscopeBin)
		return a, a.showToast("reloaded sessions", toastOK, toastQuick)
	case "enter":
		if len(a.sessions) > 0 {
			a.detailIdx = a.sessionsWin.cursor
			a.detailTab = 0
			a.detailScroll = 0
			a.screen = screenDetail
		}
		return a, nil
	}
	return a, nil
}

func (a *App) viewSessions() string {
	w := a.contentWidth()
	if len(a.sessions) == 0 {
		empty := lipgloss.JoinVertical(lipgloss.Center,
			renderCat(smallCat(moodSleeping), moodSleeping),
			"",
			styleDim.Render("no recorded sessions yet"),
			styleFaint.Render("authenticate an agent and send a prompt to record your first trace"),
		)
		body := lipgloss.Place(w, a.bodyHeight(), lipgloss.Center, lipgloss.Center, empty)
		return a.chrome("sessions", body, hints(hint("esc", "home"), hint("tab", "screens")))
	}

	var lines []string
	lines = append(lines, styleTitle.Render("recorded sessions"))
	lines = append(lines, styleDim.Render("every turn and command wrapped through interleave + runoscope is hash-chained and ed25519 signed"))
	lines = append(lines, "")
	lines = append(lines, " "+styleFaint.Render(padRight("  time", 12)+" "+padRight("agent", 17)+" "+padRight("status", 11)+" "+padRight("events", 8)+" "+"command"))

	visible := max(4, a.bodyHeight()-len(lines)-1)
	listStr := renderWindow(&a.sessionsWin, len(a.sessions), visible, w, func(i int, selected bool) string {
		r := a.sessions[i]
		dot := statusDot(r.HashChainValid, r.Risks > 0)
		cmdW := max(8, w-56)
		return " " + dot + " " +
			padRight(shortClock(r.StartedAt), 9) + " " +
			padRight(truncate(r.Agent, 17), 17) + " " +
			padRight(fmtSessionStatus(r), 11) + " " +
			padRight(fmt.Sprintf("%d", r.Events), 8) + " " +
			truncate(r.Command, cmdW)
	})
	lines = append(lines, listStr)

	help := hints(
		hint("enter", "inspect"),
		hint("↑↓", "select"),
		hint("r", "refresh"),
		hint("esc", "home"),
	)
	return a.chrome("sessions", strings.Join(lines, "\n"), help)
}

// -------------------- Session Detail Screen --------------------

func (a *App) updateDetail(msg tea.Msg) (tea.Model, tea.Cmd) {
	key, ok := msg.(tea.KeyMsg)
	if !ok {
		return a, nil
	}
	switch key.String() {
	case "esc", "backspace":
		a.screen = screenSessions
		return a, nil
	case "left", "h":
		a.detailTab = (a.detailTab + 2) % 3
		a.detailScroll = 0
		return a, nil
	case "right", "l":
		a.detailTab = (a.detailTab + 1) % 3
		a.detailScroll = 0
		return a, nil
	case "up", "k":
		if a.detailScroll > 0 {
			a.detailScroll--
		}
		return a, nil
	case "down", "j":
		a.detailScroll++
		return a, nil
	}
	return a, nil
}

func (a *App) viewDetail() string {
	if a.detailIdx < 0 || a.detailIdx >= len(a.sessions) {
		a.screen = screenSessions
		return a.viewSessions()
	}
	r := a.sessions[a.detailIdx]
	w := a.contentWidth()

	var lines []string
	dot := statusDot(r.HashChainValid, r.Risks > 0)
	lines = append(lines, dot+" "+styleFgBold.Render(r.Agent)+styleFaint.Render(" · ")+styleDim.Render(r.ID))
	lines = append(lines, styleDim.Render("workspace: ")+styleText.Render(truncate(r.Workspace, max(12, w-14))))
	lines = append(lines, styleDim.Render("command:   ")+styleText.Render(truncate(r.Command, max(12, w-14))))

	tabs := []string{"logs", "git diff", "hashes"}
	tabParts := make([]string, len(tabs))
	for i, name := range tabs {
		if i == a.detailTab {
			tabParts[i] = styleBrand.Render("[" + name + "]")
		} else {
			tabParts[i] = styleFaint.Render(" " + name + " ")
		}
	}
	lines = append(lines, "")
	lines = append(lines, strings.Join(tabParts, "  "))
	lines = append(lines, rule(w))

	var content []string
	switch a.detailTab {
	case 0:
		if len(r.Logs) == 0 {
			content = append(content, styleFaint.Render("(no stdout/terminal log lines captured)"))
		}
		for _, entry := range r.Logs {
			prefix := styleFaint.Render(fmt.Sprintf("%s #%02d ", shortClock(entry.Timestamp), entry.Seq))
			txt := entry.Text
			if strings.Contains(txt, "REDACTED") {
				txt = styleBest.Render(txt)
			} else {
				txt = styleText.Render(txt)
			}
			content = append(content, prefix+txt)
		}
	case 1:
		if len(r.ChangedFiles) > 0 {
			content = append(content, styleOK.Render("changed files: "+strings.Join(r.ChangedFiles, ", ")))
			content = append(content, "")
		}
		if strings.TrimSpace(r.Diff) == "" {
			content = append(content, styleFaint.Render("(no working-tree git diff recorded)"))
		} else {
			for _, dl := range strings.Split(r.Diff, "\n") {
				switch {
				case strings.HasPrefix(dl, "+") && !strings.HasPrefix(dl, "+++"):
					content = append(content, styleOK.Render(dl))
				case strings.HasPrefix(dl, "-") && !strings.HasPrefix(dl, "---"):
					content = append(content, styleErr.Render(dl))
				case strings.HasPrefix(dl, "@@"):
					content = append(content, styleStateTag.Render(dl))
				default:
					content = append(content, styleDim.Render(dl))
				}
			}
		}
	case 2:
		chain := styleOK.Render("valid")
		if !r.HashChainValid {
			chain = styleErr.Render("invalid / tampered")
		}
		sig := styleFaint.Render("unsigned")
		if r.Signed {
			sig = styleOK.Render("ed25519 signed · " + r.ReceiptPath)
		}
		content = append(content, styleDim.Render("hash chain   ")+chain)
		content = append(content, styleDim.Render("receipt      ")+sig)
		content = append(content, styleDim.Render("final hash   ")+styleText.Render(r.FinalHash))
		content = append(content, styleDim.Render("trace file   ")+styleText.Render(r.TracePath))
		content = append(content, styleDim.Render("events/risks ")+styleText.Render(fmt.Sprintf("%d events · %d risk finding(s)", r.Events, r.Risks)))
	}

	availH := max(3, a.bodyHeight()-len(lines))
	maxScroll := max(0, len(content)-availH)
	if a.detailScroll > maxScroll {
		a.detailScroll = maxScroll
	}
	end := min(len(content), a.detailScroll+availH)
	lines = append(lines, content[a.detailScroll:end]...)

	help := hints(
		hint("←→", "tab"),
		hint("↑↓", "scroll"),
		hint("esc", "sessions"),
	)
	return a.chrome("session detail", strings.Join(lines, "\n"), help)
}
