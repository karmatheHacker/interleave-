package tui

import (
	"fmt"
	"strings"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

type cmdGroup string

const (
	grpAntigravity cmdGroup = "antigravity"
	grpRunoscope   cmdGroup = "runoscope"
	grpInterleave  cmdGroup = "interleave"
	grpSession     cmdGroup = "session"
)

type SlashCmd struct {
	Name        string
	Args        string
	Group       cmdGroup
	Description string
	NeedsArg    bool
}

func allSlashCommands() []SlashCmd {
	return []SlashCmd{
		// ---- Antigravity & Auth ----
		{Name: "/login", Group: grpAntigravity, Description: "open auth hub (browser oauth + connect any coding agent)"},
		{Name: "/agy-login", Group: grpAntigravity, Description: "sign in to real antigravity account in browser"},
		{Name: "/agy-login-nobrowser", Group: grpAntigravity, Description: "sign in to antigravity with url + code paste"},
		{Name: "/agy-status", Group: grpAntigravity, Description: "check real antigravity auth status & account quota"},
		{Name: "/agy-usage", Group: grpAntigravity, Description: "show live antigravity quota usage"},
		{Name: "/agy-models", Group: grpAntigravity, Description: "list available antigravity models"},
		{Name: "/agy-agents", Group: grpAntigravity, Description: "list available antigravity agents"},
		{Name: "/agy-conversations", Group: grpAntigravity, Description: "list saved antigravity conversations"},
		{Name: "/agy-mcp", Group: grpAntigravity, Description: "list configured antigravity mcp servers"},
		{Name: "/agy-plugins", Group: grpAntigravity, Description: "list installed antigravity plugins"},
		{Name: "/agy-continue", Group: grpAntigravity, Description: "continue latest antigravity session interactively (recorded)"},
		{Name: "/agy-logout", Group: grpAntigravity, Description: "sign out of antigravity account and clear local session"},
		{Name: "/connect", Group: grpAntigravity, Description: "connect any coding agent (codex, gemini, claude, aider...)"},
		{Name: "/logout", Group: grpAntigravity, Description: "sign out of interleave and clear saved local credentials"},

		// ---- Runoscope ----
		{Name: "/record", Args: "<cmd>", Group: grpRunoscope, Description: "record any agent or command into a hash-chained trace", NeedsArg: true},
		{Name: "/guard", Args: "<cmd>", Group: grpRunoscope, Description: "run command under strict policy guard (blocks high-risk)", NeedsArg: true},
		{Name: "/guard-warn", Args: "<cmd>", Group: grpRunoscope, Description: "run command under warn policy guard", NeedsArg: true},
		{Name: "/verify", Group: grpRunoscope, Description: "verify sha-256 hash chain on latest recorded session"},
		{Name: "/receipt", Group: grpRunoscope, Description: "sign and verify detached ed25519 receipt for latest session"},
		{Name: "/tamper-test", Group: grpRunoscope, Description: "live demo: modify 1 byte of a trace and catch tampering"},
		{Name: "/secret-test", Group: grpRunoscope, Description: "live demo: trigger secret leak and verify auto-redaction"},
		{Name: "/guard-test", Group: grpRunoscope, Description: "live demo: strict guard blocks a dangerous command preflight"},
		{Name: "/summary", Group: grpRunoscope, Description: "print structured summary of latest recorded trace"},
		{Name: "/replay", Group: grpRunoscope, Description: "replay captured output with timestamps & sequence ids"},
		{Name: "/diff", Group: grpRunoscope, Description: "compare the two most recent recorded traces"},
		{Name: "/gate", Group: grpRunoscope, Description: "run ci safety gate check (0 high/critical risks, exit 0)"},
		{Name: "/report", Group: grpRunoscope, Description: "render interactive html timeline report and open in browser"},
		{Name: "/pdf", Group: grpRunoscope, Description: "generate formatted audit pdf for latest recorded session"},
		{Name: "/mcp-proxy", Args: "<server>", Group: grpRunoscope, Description: "wrap an mcp stdio server and audit json-rpc tool calls", NeedsArg: true},
		{Name: "/init-policy", Group: grpRunoscope, Description: "create starter runoscope policy file in active workspace"},
		{Name: "/agents", Group: grpRunoscope, Description: "scan machine for installed coding agent clis"},
		{Name: "/doctor", Group: grpRunoscope, Description: "check runoscope & local environment prerequisites"},

		// ---- Interleave ----
		{Name: "/demo-hallucination", Group: grpInterleave, Description: "live demo: catch a coding agent hallucinating a fix & fake tests"},
		{Name: "/demo-intent", Group: grpInterleave, Description: "live demo: catch intent confusion (plan skipped, scope drift, db/push)"},
		{Name: "/demo-corruption", Group: grpInterleave, Description: "live demo: catch trace corruption & deletion + recover from vault"},
		{Name: "/demo-skill-phishing", Group: grpInterleave, Description: "live demo: catch poisoned skill (hidden unicode, exfil, rug-pull)"},
		{Name: "/skill-scan", Group: grpInterleave, Description: "scan workspace skills for phishing/injection & verify sha-256 lock"},
		{Name: "/bench", Group: grpInterleave, Description: "show per-call token, latency, cost & optimization benchmark table"},
		{Name: "/integrity", Group: grpInterleave, Description: "audit ledger & recover any corrupted/deleted traces from shadow vault"},
		{Name: "/demo-audit", Group: grpInterleave, Description: "live demo: full ./.. external workspace audit, diff, redaction & pdf"},
		{Name: "/demo-all", Group: grpInterleave, Description: "run all demos back-to-back (hallucination + audit + tamper + guard + secret)"},
		{Name: "/interleave-demo", Group: grpInterleave, Description: "live demo: frozen timing triage scorer on synthetic session"},
		{Name: "/interleave-paired", Group: grpInterleave, Description: "live demo: 25s pause recorded + signed + flagged + tamper check"},
		{Name: "/interleave-inspect", Args: "<log>", Group: grpInterleave, Description: "run offline timing pause reviewer on a local session log", NeedsArg: true},
		{Name: "/interleave-stats", Group: grpInterleave, Description: "show held-out evaluation benchmarks (750 swe-chat sessions)"},
		{Name: "/interleave-tests", Group: grpInterleave, Description: "run full verification test suite (runoscope + interleave + tui)"},

		// ---- Session & Workspace ----
		{Name: "/workspace", Args: "<path>", Group: grpSession, Description: "switch active external coding workspace directory", NeedsArg: true},
		{Name: "/sessions", Group: grpSession, Description: "open recorded sessions explorer (logs, git diff, hashes)"},
		{Name: "/commands", Group: grpSession, Description: "open full unified command & demo catalog"},
		{Name: "/clear", Group: grpSession, Description: "clear current prompt transcript"},
		{Name: "/home", Group: grpSession, Description: "return to interleave home screen"},
		{Name: "/quit", Group: grpSession, Description: "exit interleave"},
	}
}

func filterSlashCommands(input string) []SlashCmd {
	raw := strings.TrimSpace(input)
	if !strings.HasPrefix(raw, "/") {
		return nil
	}
	if strings.Contains(raw, " ") {
		return nil
	}
	needle := strings.ToLower(raw)
	all := allSlashCommands()
	var matches []SlashCmd
	for _, c := range all {
		if needle == "/" ||
			strings.HasPrefix(strings.ToLower(c.Name), needle) ||
			strings.Contains(strings.ToLower(c.Name), needle[1:]) ||
			strings.Contains(strings.ToLower(string(c.Group)), needle[1:]) ||
			strings.Contains(strings.ToLower(c.Description), needle[1:]) {
			matches = append(matches, c)
		}
	}
	return matches
}

func groupBadge(g cmdGroup) string {
	switch g {
	case grpAntigravity:
		return styleOK.Render("antigravity")
	case grpRunoscope:
		return styleStateTag.Render("runoscope  ")
	case grpInterleave:
		return styleBest.Render("interleave ")
	default:
		return styleDim.Render("session    ")
	}
}

// renderSlashPopup renders a strictly fixed-width, fixed-height scrollable
// slash-command menu so arrow navigation never wraps lines or flickers.
func renderSlashPopup(matches []SlashCmd, win *listWindow, totalWidth, maxRows int) string {
	if len(matches) == 0 || maxRows < 1 {
		return ""
	}
	visible := min(maxRows, len(matches))
	start, end := win.clamp(len(matches), visible)

	// Total box width = border(2) + padding(2) + contentW = totalWidth
	contentW := max(24, totalWidth-4)
	nameW := min(23, max(12, contentW/3))
	groupW := 11
	descW := max(0, contentW-2-nameW-1-groupW-1)

	rows := make([]string, 0, visible+1)
	for i := start; i < end; i++ {
		c := matches[i]
		label := c.Name
		if c.Args != "" {
			label += " " + c.Args
		}
		nameCol := fitPadRight(label, nameW)
		desc := ""
		if descW > 0 {
			desc = " " + fitPadRight(c.Description, descW)
		}
		if i == win.cursor {
			plain := " " + nameCol + " " + fitPadRight(string(c.Group), groupW) + desc
			rows = append(rows, styleSelected.Render("▍"+fitPadRight(plain, contentW-1)))
		} else {
			styled := "  " + styleBrand.Render(nameCol) + " " + groupBadge(c.Group) + styleDim.Render(desc)
			rows = append(rows, fitPadRight(styled, contentW))
		}
	}
	footer := fmt.Sprintf("  %d/%d · ↑↓ scroll · pgup/pgdn jump · enter run · tab fill", win.cursor+1, len(matches))
	rows = append(rows, styleFaint.Render(fitPadRight(footer, contentW)))

	return lipgloss.NewStyle().
		Border(lipgloss.RoundedBorder()).
		BorderForeground(colBorder).
		Padding(0, 1).
		Render(strings.Join(rows, "\n"))
}

// -------------------- Unified Commands & Showcase Screen --------------------

type commandsModel struct {
	list   listWindow
	filter int // 0=all, 1=antigravity, 2=runoscope, 3=interleave
}

func (a *App) filteredCatalog() []SlashCmd {
	all := allSlashCommands()
	if a.commands.filter == 0 {
		return all
	}
	want := []cmdGroup{"", grpAntigravity, grpRunoscope, grpInterleave}[a.commands.filter]
	var out []SlashCmd
	for _, c := range all {
		if c.Group == want {
			out = append(out, c)
		}
	}
	return out
}

func (a *App) commandsVisibleRows() int {
	return max(4, a.bodyHeight()-6)
}

func (a *App) updateCommands(msg tea.Msg) (tea.Model, tea.Cmd) {
	key, ok := msg.(tea.KeyMsg)
	if !ok {
		return a, nil
	}
	items := a.filteredCatalog()
	visible := a.commandsVisibleRows()

	switch key.String() {
	case "esc":
		return a, a.navigate(screenHome)
	case "up", "k":
		a.commands.list.move(-1, len(items), visible)
		return a, nil
	case "down", "j":
		a.commands.list.move(1, len(items), visible)
		return a, nil
	case "pgup", "ctrl+u":
		a.commands.list.move(-visible, len(items), visible)
		return a, nil
	case "pgdown", "ctrl+d":
		a.commands.list.move(visible, len(items), visible)
		return a, nil
	case "home", "g":
		a.commands.list.cursor = 0
		a.commands.list.offset = 0
		return a, nil
	case "end", "G":
		a.commands.list.move(len(items), len(items), visible)
		return a, nil
	case "left", "h":
		a.commands.filter = (a.commands.filter + 3) % 4
		a.commands.list.cursor = 0
		a.commands.list.offset = 0
		return a, nil
	case "right", "l":
		a.commands.filter = (a.commands.filter + 1) % 4
		a.commands.list.cursor = 0
		a.commands.list.offset = 0
		return a, nil
	case "enter":
		if len(items) == 0 {
			return a, nil
		}
		chosen := items[a.commands.list.cursor]
		if chosen.NeedsArg {
			a.screen = screenPrompt
			a.chat.input.SetValue(chosen.Name + " ")
			a.chat.input.CursorEnd()
			return a, tea.Batch(a.chat.input.Focus(), a.showToast("complete args and press enter", toastOK, toastQuick))
		}
		return a.dispatchSlashCommand(chosen.Name)
	}
	return a, nil
}

func (a *App) viewCommands() string {
	w := a.contentWidth()
	items := a.filteredCatalog()
	visible := a.commandsVisibleRows()
	a.commands.list.clamp(len(items), visible)

	tabs := []string{"all", "antigravity", "runoscope", "interleave"}
	tabParts := make([]string, len(tabs))
	for i, name := range tabs {
		if i == a.commands.filter {
			tabParts[i] = styleBrand.Render("[" + name + "]")
		} else {
			tabParts[i] = styleFaint.Render(" " + name + " ")
		}
	}
	tabLeft := strings.Join(tabParts, "  ")
	counter := styleDim.Render(fmt.Sprintf("%d / %d", a.commands.list.cursor+1, len(items)))
	gap := max(2, w-fastWidth(tabLeft)-fastWidth(counter))
	tabRow := tabLeft + repeatSpace(gap) + counter

	var lines []string
	lines = append(lines, styleTitle.Render("commands & live demonstrations"))
	lines = append(lines, styleDim.Render("every antigravity, runoscope, and interleave feature in one place · type / anywhere or press enter here"))
	lines = append(lines, "")
	lines = append(lines, tabRow)
	lines = append(lines, " "+styleFaint.Render(padRight("  command", 26)+" "+padRight("group", 12)+" "+"what it does"))

	listStr := renderWindow(&a.commands.list, len(items), visible, w, func(i int, selected bool) string {
		c := items[i]
		label := c.Name
		if c.Args != "" {
			label += " " + c.Args
		}
		descW := max(10, w-42)
		return " " + padRight(truncate(label, 25), 25) + " " + padRight(string(c.Group), 12) + " " + truncate(c.Description, descW)
	})
	lines = append(lines, listStr)

	help := hints(
		hint("enter", "run feature"),
		hint("↑↓", "scroll"),
		hint("pgup/dn", "page"),
		hint("←→", "category"),
		hint("esc", "home"),
	)
	return a.chrome("commands", strings.Join(lines, "\n"), help)
}
