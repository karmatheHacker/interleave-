package tui

import (
	"fmt"
	"strings"

	"github.com/charmbracelet/bubbles/textinput"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

type homeDest struct {
	name   string
	screen screen
}

type homeModel struct {
	input       textinput.Model
	menu        int
	menuFocused bool
	slashWin    listWindow
}

func newHomeModel() homeModel {
	ti := textinput.New()
	ti.Placeholder = "type / for commands, login, or a prompt..."
	ti.CharLimit = 2048
	ti.Width = 50
	ti.Prompt = "❯ "
	ti.PromptStyle = styleBrand
	ti.TextStyle = styleFg
	ti.PlaceholderStyle = styleFaint
	ti.Cursor.Style = styleBrand
	ti.Focus()
	return homeModel{input: ti}
}

func (a *App) homeDestinations() []homeDest {
	var dests []homeDest
	if a.profile != nil {
		dests = append(dests, homeDest{"prompt", screenPrompt})
	}
	dests = append(dests,
		homeDest{"login", screenLogin},
		homeDest{"commands", screenCommands},
		homeDest{"agents", screenAgents},
		homeDest{"sessions", screenSessions},
	)
	return dests
}

func (a *App) focusHomeInput() tea.Cmd {
	a.home.menuFocused = false
	return a.home.input.Focus()
}

func (a *App) cycleHomeFocus(reverse bool) tea.Cmd {
	n := len(a.homeDestinations())
	if !a.home.menuFocused {
		a.home.menu = 0
		if reverse {
			a.home.menu = n - 1
		}
		a.home.menuFocused = true
		a.home.input.Blur()
		return nil
	}
	if reverse {
		a.home.menu--
	} else {
		a.home.menu++
	}
	if a.home.menu < 0 || a.home.menu >= n {
		return a.focusHomeInput()
	}
	return nil
}

func (a *App) homeSlashMatches() []SlashCmd {
	if a.home.menuFocused {
		return nil
	}
	return filterSlashCommands(a.home.input.Value())
}

func (a *App) homePopupMaxRows() int {
	return min(10, max(4, a.bodyHeight()-12))
}

func (a *App) updateHome(msg tea.Msg) (tea.Model, tea.Cmd) {
	key, ok := msg.(tea.KeyMsg)
	if !ok {
		var cmd tea.Cmd
		a.home.input, cmd = a.home.input.Update(msg)
		return a, cmd
	}

	matches := a.homeSlashMatches()
	if len(matches) > 0 {
		vis := min(a.homePopupMaxRows(), len(matches))
		switch key.String() {
		case "up":
			a.home.slashWin.move(-1, len(matches), vis)
			return a, nil
		case "down":
			a.home.slashWin.move(1, len(matches), vis)
			return a, nil
		case "pgup":
			a.home.slashWin.move(-vis, len(matches), vis)
			return a, nil
		case "pgdown":
			a.home.slashWin.move(vis, len(matches), vis)
			return a, nil
		case "tab":
			a.home.slashWin.clamp(len(matches), vis)
			chosen := matches[a.home.slashWin.cursor]
			val := chosen.Name
			if chosen.NeedsArg {
				val += " "
			}
			a.home.input.SetValue(val)
			a.home.input.CursorEnd()
			a.home.slashWin = listWindow{}
			return a, nil
		case "enter":
			a.home.slashWin.clamp(len(matches), vis)
			chosen := matches[a.home.slashWin.cursor]
			a.home.slashWin = listWindow{}
			if chosen.NeedsArg {
				a.home.input.SetValue(chosen.Name + " ")
				a.home.input.CursorEnd()
				return a, nil
			}
			a.home.input.SetValue("")
			return a.dispatchSlashCommand(chosen.Name)
		case "esc":
			a.home.input.SetValue("")
			a.home.slashWin = listWindow{}
			return a, nil
		}
	}

	switch key.String() {
	case "enter":
		a.errText = ""
		if a.home.menuFocused {
			dests := a.homeDestinations()
			idx := min(a.home.menu, len(dests)-1)
			return a, a.navigate(dests[idx].screen)
		}
		raw := strings.TrimSpace(a.home.input.Value())
		if raw == "" {
			return a, nil
		}
		a.home.input.SetValue("")
		a.home.slashWin = listWindow{}
		if strings.HasPrefix(raw, "/") {
			return a.dispatchSlashCommand(raw)
		}
		return a.handleCommand(raw)
	case "up":
		if a.home.menuFocused && a.home.menu > 0 {
			a.home.menu--
			return a, nil
		}
		return a, a.focusHomeInput()
	case "down":
		if a.home.menuFocused {
			a.home.menu = min(len(a.homeDestinations())-1, a.home.menu+1)
		} else {
			a.home.menu = 0
			a.home.menuFocused = true
			a.home.input.Blur()
		}
		return a, nil
	case "esc":
		a.errText = ""
		if a.home.menuFocused {
			return a, a.focusHomeInput()
		}
		a.home.input.SetValue("")
		a.home.slashWin = listWindow{}
		return a, nil
	}

	if a.home.menuFocused {
		if key.Type != tea.KeyRunes && key.Type != tea.KeySpace && key.Type != tea.KeyBackspace && key.Type != tea.KeyCtrlV {
			return a, nil
		}
		focus := a.focusHomeInput()
		prev := a.home.input.Value()
		var cmd tea.Cmd
		a.home.input, cmd = a.home.input.Update(msg)
		if a.home.input.Value() != prev {
			a.home.slashWin = listWindow{}
		}
		return a, tea.Batch(focus, cmd)
	}
	prev := a.home.input.Value()
	var cmd tea.Cmd
	a.home.input, cmd = a.home.input.Update(msg)
	if a.home.input.Value() != prev {
		a.home.slashWin = listWindow{}
	}
	return a, cmd
}

func (a *App) findAgentByInput(token string) (AgentEntry, bool) {
	low := strings.ToLower(token)
	if low == "anti-gravity" || low == "antigravity" || low == "agy" {
		low = "agy"
	}
	for _, ag := range a.agents {
		if strings.ToLower(ag.Command) == low || strings.ToLower(ag.Name) == low {
			return ag, true
		}
	}
	return AgentEntry{}, false
}

func (a *App) handleCommand(raw string) (tea.Model, tea.Cmd) {
	parts := splitCommand(raw)
	if len(parts) == 0 {
		return a, nil
	}
	first := strings.ToLower(parts[0])

	switch first {
	case "login", "auth":
		if len(parts) >= 2 {
			if ag, ok := a.findAgentByInput(parts[1]); ok {
				return a, a.beginBrowserAuth(ag)
			}
		}
		return a, a.navigate(screenLogin)
	case "logout":
		return a.dispatchSlashCommand("/logout")
	case "commands", "help":
		return a, a.navigate(screenCommands)
	case "prompt", "chat":
		if a.profile == nil {
			return a, a.navigate(screenLogin)
		}
		return a, a.navigate(screenPrompt)
	case "agents":
		return a, a.navigate(screenAgents)
	case "sessions", "logs":
		return a, a.navigate(screenSessions)
	case "quit", "exit":
		return a, tea.Quit
	}

	if ag, ok := a.findAgentByInput(parts[0]); ok {
		if len(parts) > 1 && ag.Authed {
			a.profile = &AuthProfile{
				Agent:      ag.Name,
				Command:    ag.Command,
				Workspace:  a.workspace,
				AuthSource: ag.AuthSource,
			}
			a.screen = screenPrompt
			return a, tea.Batch(a.chat.input.Focus(), a.startPromptTurn(strings.Join(parts[1:], " ")))
		}
		cmdSlice, err := resolveAgentCommand(ag, parts[1:]...)
		if err != nil {
			a.errText = err.Error()
			return a, nil
		}
		return a, a.execWrapped(cmdSlice)
	}

	if a.profile != nil {
		a.screen = screenPrompt
		return a, tea.Batch(a.chat.input.Focus(), a.startPromptTurn(raw))
	}

	return a, a.execWrapped(parts)
}

func (a *App) viewHome() string {
	th := a.termHeight()
	w := a.contentWidth()

	fieldW := max(8, min(62, w))
	a.home.input.Width = max(1, fieldW-6)
	if a.profile != nil {
		a.home.input.Placeholder = fmt.Sprintf("ask %s, or type / for all commands...", strings.ToLower(a.profile.Agent))
	} else {
		a.home.input.Placeholder = "type / for commands, login, or any agent..."
	}

	border := colBrand
	if a.home.menuFocused {
		border = colBorder
	}
	field := lipgloss.NewStyle().
		Border(lipgloss.RoundedBorder()).
		BorderForeground(border).
		Padding(0, 1).
		Width(max(1, fieldW-4)).
		Render(a.home.input.View())

	matches := a.homeSlashMatches()
	popupOpen := len(matches) > 0

	tagline := "run any coding agent, keep every signed log"
	if a.profile != nil {
		tagline = fmt.Sprintf("connected to %s · interleave is watching all records", strings.ToLower(a.profile.Agent))
	}
	subHint := styleFaint.Render("type / for all commands  ·  ↑↓ menu then enter")

	var hero string
	if popupOpen {
		// Compact, strictly stable layout when `/` palette is open so arrow
		// navigation never clips or jumps on any terminal height.
		popupW := min(92, w)
		popup := renderSlashPopup(matches, &a.home.slashWin, popupW, a.homePopupMaxRows())
		if th < 28 || w < 44 {
			hero = lipgloss.JoinVertical(lipgloss.Center,
				styleBrand.Render("interleave  /ᐠ｡ꞈ｡ᐟ\\"),
				field,
				popup,
			)
		} else {
			hero = lipgloss.JoinVertical(lipgloss.Center,
				renderLogo(),
				"",
				field,
				popup,
			)
		}
	} else if th < 24 || w < 44 {
		hero = lipgloss.JoinVertical(lipgloss.Center,
			styleBrand.Render("interleave  /ᐠ｡ꞈ｡ᐟ\\"),
			field,
			"",
			a.homeMenuView(),
		)
	} else {
		hero = lipgloss.JoinVertical(lipgloss.Center,
			renderCat(smallCat(moodHappy), moodHappy),
			"",
			renderLogo(),
			"",
			styleDim.Render(tagline),
			"",
			field,
			subHint,
			"",
			a.homeMenuView(),
		)
	}
	hero = fitBlockWidth(hero, w)
	body := lipgloss.Place(w, a.bodyHeight(), lipgloss.Center, lipgloss.Center, hero)
	help := hints(
		hint("/", "commands"),
		hint("enter", "run"),
		hint("↑↓", "menu"),
		hint("tab", "screens"),
		hint("^c", "quit"),
	)
	return a.chrome("home", body, help)
}

func (a *App) homeMenuView() string {
	loginDesc := "authenticate antigravity or connect any coding agent"
	promptDesc := ""
	if a.profile != nil {
		src := ""
		if a.profile.AuthSource != "" {
			src = " · " + a.profile.AuthSource
		}
		loginDesc = fmt.Sprintf("signed in · %s%s · switch / logout", strings.ToLower(a.profile.Agent), src)
		promptDesc = fmt.Sprintf("prompt %s inside interleave · live recording", strings.ToLower(a.profile.Agent))
	}

	ready := 0
	authed := 0
	for _, ag := range a.agents {
		if ag.Available || ag.NpmPackage != "" {
			ready++
		}
		if ag.Authed {
			authed++
		}
	}
	agentsDesc := fmt.Sprintf("%d ready (%d authenticated) · launch any agent", ready, authed)
	cmdsDesc := fmt.Sprintf("%d antigravity, runoscope & interleave commands", len(allSlashCommands()))

	sessionsDesc := "nothing recorded yet"
	switch n := len(a.sessions); {
	case n == 1:
		sessionsDesc = "1 recorded session"
	case n > 1:
		sessionsDesc = fmt.Sprintf("%d recorded sessions", n)
	}

	descs := map[screen]string{
		screenPrompt:   promptDesc,
		screenLogin:    loginDesc,
		screenCommands: cmdsDesc,
		screenAgents:   agentsDesc,
		screenSessions: sessionsDesc,
	}

	menu := a.homeDestinations()
	rows := make([]string, len(menu))
	for i, d := range menu {
		name := padRight(d.name, 14)
		if a.home.menuFocused && i == a.home.menu {
			rows[i] = styleBrand.Render("→ ") + styleFgBold.Render(name) + " " + styleDim.Render(descs[d.screen])
		} else {
			rows[i] = styleFaint.Render("  ") + styleDim.Render(name) + " " + styleFaint.Render(descs[d.screen])
		}
	}
	return lipgloss.JoinVertical(lipgloss.Left, rows...)
}
