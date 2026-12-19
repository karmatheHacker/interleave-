package tui

import (
	"fmt"
	"os/exec"
	"strings"

	tea "github.com/charmbracelet/bubbletea"
)

type screen int

const (
	screenHome screen = iota
	screenPrompt
	screenLogin
	screenCommands
	screenAgents
	screenSessions
	screenDetail
)

type execDoneMsg struct {
	tracePath   string
	receiptPath string
	err         error
}

type authExecDoneMsg struct {
	agent AgentEntry
	err   error
}

type installDoneMsg struct {
	agent AgentEntry
	err   error
}

type browserAuthDoneMsg struct {
	approval AuthApproval
}

type logoutDoneMsg struct {
	provider string
	err      error
}

type App struct {
	width, height int
	screen        screen

	workspace    string
	homeDir      string
	runoscopeBin string
	profile      *AuthProfile
	agents       []AgentEntry
	sessions     []SessionRecord

	home        homeModel
	chat        chatModel
	login       loginModel
	commands    commandsModel
	agentsWin   listWindow
	sessionsWin listWindow

	detailIdx    int
	detailTab    int
	detailScroll int

	toast   toastState
	errText string
}

func NewApp(cwd string) *App {
	homeDir := interleaveHome(cwd)
	runo := findRunoscope(cwd)
	prof := loadProfile(homeDir)
	ws := cwd
	if prof != nil && prof.Workspace != "" {
		ws = prof.Workspace
	}
	agents := knownAgents(homeDir)
	if prof == nil {
		for _, ag := range agents {
			if ag.Command == "agy" && ag.Authed {
				_, _, pubHex := ensureSigningKeys(homeDir, runo)
				prof = &AuthProfile{
					AuthID:     "auth_" + randomHex(8),
					Agent:      ag.Name,
					Command:    ag.Command,
					Workspace:  ws,
					PublicKey:  pubHex,
					AuthSource: ag.AuthSource,
				}
				break
			}
		}
	}
	return &App{
		screen:       screenHome,
		workspace:    ws,
		homeDir:      homeDir,
		runoscopeBin: runo,
		profile:      prof,
		agents:       agents,
		sessions:     loadAllSessions(homeDir, runo),
		home:         newHomeModel(),
		chat:         newChatModel(),
		login:        newLoginModel(ws),
	}
}

func (a *App) Init() tea.Cmd {
	// Pre-warm Antigravity's shared local server in the background so prompts
	// respond at native `agy` speed without cold-starting on every turn.
	go func() {
		if p, err := exec.LookPath("agy"); err == nil && p != "" {
			_ = exec.Command(p, "server", "start").Run()
		}
	}()
	return a.home.input.Focus()
}

func (a *App) navigate(dst screen) tea.Cmd {
	a.errText = ""
	a.screen = dst
	switch dst {
	case screenHome:
		return a.focusHomeInput()
	case screenPrompt:
		return a.chat.input.Focus()
	case screenLogin:
		a.login.editingWS = false
		a.login.editingKey = false
		a.login.customCmdMode = false
		a.agents = knownAgents(a.homeDir)
		return nil
	case screenCommands:
		return nil
	case screenAgents:
		a.agents = knownAgents(a.homeDir)
		return nil
	case screenSessions:
		a.sessions = loadAllSessions(a.homeDir, a.runoscopeBin)
		return nil
	}
	return nil
}

func (a *App) nextScreen() tea.Cmd {
	var order []screen
	if a.profile != nil {
		order = []screen{screenPrompt, screenHome, screenLogin, screenCommands, screenAgents, screenSessions}
	} else {
		order = []screen{screenHome, screenLogin, screenCommands, screenAgents, screenSessions}
	}
	cur := a.screen
	if cur == screenDetail {
		cur = screenSessions
	}
	for i, s := range order {
		if s == cur {
			return a.navigate(order[(i+1)%len(order)])
		}
	}
	return a.navigate(screenHome)
}

func (a *App) sessionChip() string {
	var parts []string
	if a.profile != nil {
		parts = append(parts, styleOK.Render("● "+strings.ToLower(a.profile.Agent)))
	}
	if n := len(a.sessions); n > 0 {
		label := "session"
		if n > 1 {
			label = "sessions"
		}
		parts = append(parts, styleDim.Render(fmt.Sprintf("%d %s", n, label)))
	}
	return strings.Join(parts, styleFaint.Render(" · "))
}

func (a *App) execWrapped(cmdArgs []string) tea.Cmd {
	if a.runoscopeBin == "" {
		a.errText = "runoscope binary not found · build runoscope/Cargo.toml first"
		return nil
	}
	tracePath, receiptPath := newTracePaths(a.homeDir)
	runoArgs := []string{
		"record",
		"--pty",
		"--timeout-seconds", "3600",
		"--repo", a.workspace,
		"-o", tracePath,
		"--",
	}
	runoArgs = append(runoArgs, cmdArgs...)
	c := exec.Command(a.runoscopeBin, runoArgs...)
	c.Dir = a.workspace
	c.Env = buildChildEnv(a.homeDir)
	return tea.ExecProcess(c, func(err error) tea.Msg {
		return execDoneMsg{
			tracePath:   tracePath,
			receiptPath: receiptPath,
			err:         err,
		}
	})
}

func (a *App) execGuarded(mode string, cmdArgs []string) tea.Cmd {
	if a.runoscopeBin == "" {
		a.errText = "runoscope binary not found"
		return nil
	}
	tracePath, receiptPath := newTracePaths(a.homeDir)
	runoArgs := []string{
		"guard",
		"--mode", mode,
		"--repo", a.workspace,
		"-o", tracePath,
		"--",
	}
	runoArgs = append(runoArgs, cmdArgs...)
	c := exec.Command(a.runoscopeBin, runoArgs...)
	c.Dir = a.workspace
	c.Env = buildChildEnv(a.homeDir)
	return tea.ExecProcess(c, func(err error) tea.Msg {
		return execDoneMsg{
			tracePath:   tracePath,
			receiptPath: receiptPath,
			err:         err,
		}
	})
}

func (a *App) execMcpProxy(cmdArgs []string) tea.Cmd {
	if a.runoscopeBin == "" {
		a.errText = "runoscope binary not found"
		return nil
	}
	tracePath, receiptPath := newTracePaths(a.homeDir)
	runoArgs := []string{"mcp-proxy", "-o", tracePath, "--"}
	runoArgs = append(runoArgs, cmdArgs...)
	c := exec.Command(a.runoscopeBin, runoArgs...)
	c.Dir = a.workspace
	c.Env = buildChildEnv(a.homeDir)
	return tea.ExecProcess(c, func(err error) tea.Msg {
		return execDoneMsg{
			tracePath:   tracePath,
			receiptPath: receiptPath,
			err:         err,
		}
	})
}

func (a *App) execDirectAuth(ag AgentEntry, cmdArgs []string) tea.Cmd {
	c := exec.Command(cmdArgs[0], cmdArgs[1:]...)
	c.Dir = a.workspace
	c.Env = buildChildEnv(a.homeDir)
	return tea.ExecProcess(c, func(err error) tea.Msg {
		return authExecDoneMsg{agent: ag, err: err}
	})
}

func (a *App) execInstallAgent(ag AgentEntry) tea.Cmd {
	c := exec.Command("npm", "install", "-g", ag.NpmPackage)
	c.Dir = a.workspace
	return tea.ExecProcess(c, func(err error) tea.Msg {
		return installDoneMsg{agent: ag, err: err}
	})
}

func (a *App) slashPopupOpen() bool {
	if a.screen == screenHome && len(a.homeSlashMatches()) > 0 {
		return true
	}
	if a.screen == screenPrompt && len(a.chatSlashMatches()) > 0 {
		return true
	}
	return false
}

func (a *App) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		a.width, a.height = msg.Width, msg.Height
		return a, nil

	case clearToastMsg:
		if msg.gen == a.toast.gen {
			a.toast.text = ""
		}
		return a, nil

	case streamLineMsg:
		return a.updatePrompt(msg)

	case browserAuthDoneMsg:
		a.closeBrowserFlow()
		return a, a.completeBrowserLogin(msg.approval)

	case logoutDoneMsg:
		a.agents = knownAgents(a.homeDir)
		a.screen = screenHome
		if msg.err != nil {
			a.errText = fmt.Sprintf("%s logout returned: %v", msg.provider, msg.err)
			return a, a.focusHomeInput()
		}
		return a, tea.Batch(a.focusHomeInput(), a.showToast("signed out of "+msg.provider, toastOK, toastLong))

	case execDoneMsg:
		rec, err := finalizeTrace(a.runoscopeBin, a.homeDir, msg.tracePath, msg.receiptPath)
		a.sessions = loadAllSessions(a.homeDir, a.runoscopeBin)
		focus := a.focusHomeInput()
		if err != nil || rec == nil {
			if msg.err != nil {
				a.errText = fmt.Sprintf("command exited: %v", msg.err)
			}
			return a, focus
		}
		tone := toastOK
		if !rec.HashChainValid || rec.Risks > 0 {
			tone = toastWarn
		}
		summary := fmt.Sprintf("saved %s · %d events · %d file(s)", rec.Agent, rec.Events, len(rec.ChangedFiles))
		if rec.Risks > 0 {
			summary += fmt.Sprintf(" · %d risk(s)", rec.Risks)
		}
		return a, tea.Batch(focus, a.showToast(summary, tone, toastLong))

	case authExecDoneMsg:
		a.agents = knownAgents(a.homeDir)
		var matched *AgentEntry
		for i := range a.agents {
			if a.agents[i].Command == msg.agent.Command {
				matched = &a.agents[i]
				break
			}
		}
		if matched != nil && matched.Authed {
			return a, a.completeLogin(matched.Name, matched.Command, matched.AuthSource)
		}
		if msg.err == nil {
			return a, a.completeLogin(msg.agent.Name, msg.agent.Command, "oauth")
		}
		a.errText = fmt.Sprintf("%s login failed (%v) · try n (no-browser) or a (api key)", msg.agent.Name, msg.err)
		return a, a.showToast("try n (no-browser) or a (api key)", toastWarn, toastLong)

	case installDoneMsg:
		a.agents = knownAgents(a.homeDir)
		if msg.err != nil {
			a.errText = fmt.Sprintf("install failed for %s: %v", msg.agent.Name, msg.err)
			return a, nil
		}
		return a, a.showToast("installed "+msg.agent.Name+" · press enter to login", toastOK, toastLong)

	case tea.KeyMsg:
		if msg.String() == "ctrl+c" {
			a.closeBrowserFlow()
			return a, tea.Quit
		}
		if msg.String() == "ctrl+l" && !a.loginInputActive() {
			return a, a.navigate(screenLogin)
		}
		if msg.String() == "tab" && !a.loginInputActive() && !a.slashPopupOpen() {
			if a.screen == screenDetail {
				a.detailTab = (a.detailTab + 1) % 3
				a.detailScroll = 0
				return a, nil
			}
			return a, a.nextScreen()
		}
		if msg.String() == "shift+tab" && a.screen == screenHome && !a.slashPopupOpen() {
			return a, a.cycleHomeFocus(true)
		}
	}

	switch a.screen {
	case screenHome:
		return a.updateHome(msg)
	case screenPrompt:
		return a.updatePrompt(msg)
	case screenLogin:
		return a.updateLogin(msg)
	case screenCommands:
		return a.updateCommands(msg)
	case screenAgents:
		return a.updateAgents(msg)
	case screenSessions:
		return a.updateSessions(msg)
	case screenDetail:
		return a.updateDetail(msg)
	}
	return a, nil
}

func (a *App) View() string {
	switch a.screen {
	case screenHome:
		return a.viewHome()
	case screenPrompt:
		return a.viewPrompt()
	case screenLogin:
		return a.viewLogin()
	case screenCommands:
		return a.viewCommands()
	case screenAgents:
		return a.viewAgents()
	case screenSessions:
		return a.viewSessions()
	case screenDetail:
		return a.viewDetail()
	}
	return a.viewHome()
}
