package tui

import (
	"bufio"
	"fmt"
	"io"
	"os/exec"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/textinput"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

type promptTurn struct {
	Prompt     string
	Lines      []string
	Running    bool
	Receipt    string
	Failed     bool
	TraceID    string
	DiffInfo   string
	Audit      *AuditVerdict
	ShowTraced bool
}

type streamEvent struct {
	line          string
	done          bool
	err           error
	tracePath     string
	receiptPath   string
	customReceipt string
	customDiff    string
	delta         TurnDelta
	elapsed       time.Duration
	record        *SessionRecord
}

type streamLineMsg struct {
	turnIdx int
	ev      streamEvent
	ch      <-chan streamEvent
}

type chatModel struct {
	input         textinput.Model
	turns         []promptTurn
	scroll        int
	pinBottom     bool
	lastMaxScroll int
	busy          bool
	turnSeq       int
	slashWin      listWindow
	activeCh      <-chan streamEvent
}

func newChatModel() chatModel {
	ti := textinput.New()
	ti.Placeholder = "type a prompt, or / for all commands..."
	ti.CharLimit = 4096
	ti.Width = 60
	ti.Prompt = "❯ "
	ti.PromptStyle = styleBrand
	ti.TextStyle = styleFg
	ti.PlaceholderStyle = styleFaint
	ti.Cursor.Style = styleBrand
	return chatModel{input: ti, pinBottom: true}
}

func waitForStream(turnIdx int, ch <-chan streamEvent) tea.Cmd {
	return func() tea.Msg {
		ev, ok := <-ch
		if !ok {
			return streamLineMsg{turnIdx: turnIdx, ev: streamEvent{done: true}, ch: nil}
		}
		return streamLineMsg{turnIdx: turnIdx, ev: ev, ch: ch}
	}
}

func (a *App) activeAgentEntry() AgentEntry {
	if a.profile != nil {
		for _, ag := range a.agents {
			if strings.EqualFold(ag.Command, a.profile.Command) || strings.EqualFold(ag.Name, a.profile.Agent) {
				return ag
			}
		}
		return AgentEntry{
			Name:      a.profile.Agent,
			Command:   a.profile.Command,
			Available: true,
			Authed:    true,
		}
	}
	if len(a.agents) > 0 {
		return a.agents[0]
	}
	return AgentEntry{Name: "Antigravity", Command: "agy"}
}

func (a *App) startPromptTurn(prompt string) tea.Cmd {
	ag := a.activeAgentEntry()
	continueConv := a.chat.turnSeq > 0
	cmdSlice, err := buildPromptCommand(ag, prompt, continueConv)
	if err != nil {
		a.errText = err.Error()
		return nil
	}

	tracePath, receiptPath := newTracePaths(a.homeDir)
	var execCmd *exec.Cmd
	if a.runoscopeBin != "" {
		runoArgs := []string{"record", "--repo", a.workspace, "-o", tracePath, "--"}
		runoArgs = append(runoArgs, cmdSlice...)
		execCmd = exec.Command(a.runoscopeBin, runoArgs...)
	} else {
		execCmd = exec.Command(cmdSlice[0], cmdSlice[1:]...)
	}
	execCmd.Dir = a.workspace
	execCmd.Env = buildChildEnv(a.homeDir)

	turnIdx := len(a.chat.turns)
	a.chat.turns = append(a.chat.turns, promptTurn{
		Prompt:  prompt,
		Running: true,
	})
	a.chat.busy = true
	a.chat.turnSeq++
	a.chat.pinBottom = true
	a.errText = ""

	ch := make(chan streamEvent, 128)
	a.chat.activeCh = ch
	wsRoot := a.workspace

	go func() {
		defer close(ch)
		beforeSnap := takeWorkspaceSnapshot(wsRoot)
		startedAt := time.Now()

		stdout, err := execCmd.StdoutPipe()
		if err != nil {
			ch <- streamEvent{done: true, err: err, tracePath: tracePath, receiptPath: receiptPath}
			return
		}
		stderr, err := execCmd.StderrPipe()
		if err != nil {
			ch <- streamEvent{done: true, err: err, tracePath: tracePath, receiptPath: receiptPath}
			return
		}
		if err := execCmd.Start(); err != nil {
			ch <- streamEvent{done: true, err: err, tracePath: tracePath, receiptPath: receiptPath}
			return
		}

		readStream := func(r io.Reader) {
			sc := bufio.NewScanner(r)
			sc.Buffer(make([]byte, 0, 64*1024), 1024*1024)
			for sc.Scan() {
				ln := sc.Text()
				if strings.HasPrefix(ln, "trace: ") || strings.HasPrefix(ln, "exit: ") || strings.HasPrefix(ln, "risks: ") {
					continue
				}
				ch <- streamEvent{line: ln}
			}
		}

		doneErr := make(chan struct{})
		go func() {
			readStream(stderr)
			close(doneErr)
		}()
		readStream(stdout)
		<-doneErr

		waitErr := execCmd.Wait()
		afterSnap := takeWorkspaceSnapshot(wsRoot)
		delta := diffSnapshots(beforeSnap, afterSnap)
		rec, _ := finalizeTrace(a.runoscopeBin, a.homeDir, tracePath, receiptPath)
		ch <- streamEvent{
			done:        true,
			err:         waitErr,
			tracePath:   tracePath,
			receiptPath: receiptPath,
			delta:       delta,
			elapsed:     time.Since(startedAt),
			record:      rec,
		}
	}()

	return waitForStream(turnIdx, ch)
}

func (a *App) chatSlashMatches() []SlashCmd {
	return filterSlashCommands(a.chat.input.Value())
}

func (a *App) chatPopupMaxRows() int {
	return min(10, max(4, a.bodyHeight()-9))
}

func (a *App) updatePrompt(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case streamLineMsg:
		if msg.turnIdx >= 0 && msg.turnIdx < len(a.chat.turns) {
			t := &a.chat.turns[msg.turnIdx]
			if !msg.ev.done {
				t.Lines = append(t.Lines, msg.ev.line)
				a.chat.pinBottom = true
				if msg.ch != nil {
					return a, waitForStream(msg.turnIdx, msg.ch)
				}
				return a, nil
			}
			t.Running = false
			a.chat.busy = false
			a.chat.activeCh = nil
			if msg.ev.customReceipt != "" || msg.ev.tracePath == "" {
				if msg.ev.err != nil {
					t.Failed = true
					if len(t.Lines) == 0 {
						t.Lines = append(t.Lines, fmt.Sprintf("error: %v", msg.ev.err))
					}
				}
				t.Receipt = msg.ev.customReceipt
				t.DiffInfo = msg.ev.customDiff
				a.sessions = loadAllSessions(a.homeDir, a.runoscopeBin)
				a.chat.pinBottom = true
				if t.Receipt != "" {
					tone := toastOK
					if msg.ev.err != nil {
						tone = toastWarn
					}
					return a, a.showToast(t.Receipt, tone, toastQuick)
				}
				return a, nil
			}
			// Use the already-signed record prepared in the background goroutine (0ms UI latency!)
			rec := msg.ev.record
			if rec != nil {
				a.sessions = append([]SessionRecord{*rec}, a.sessions...)
				t.TraceID = rec.ID
				auditStart := time.Now()
				verdict := a.runAutoAudit(t.Prompt, t.Lines, rec, msg.ev.delta, msg.ev.elapsed)
				auditElapsed := time.Since(auditStart)
				t.Audit = &verdict
				t.ShowTraced = (a.chat.turnSeq%3 == 1)
				agentName := "agent"
				if a.profile != nil && a.profile.Agent != "" {
					agentName = a.profile.Agent
				}
				ctxTok := EstimateTokens(strings.Join(msg.ev.delta.DiffPreview, "\n"))
				RecordCallBenchmark(a.homeDir, agentName, t.Prompt, ctxTok, t.Lines, msg.ev.elapsed, auditElapsed, msg.ev.delta.TotalChanged(), len(verdict.Issues))
				a.chat.pinBottom = true
				if len(verdict.Issues) > 0 {
					return a, a.showToast(fmt.Sprintf("%d issue(s) flagged", len(verdict.Issues)), toastWarn, toastLong)
				}
				return a, nil
			}
			if msg.ev.err != nil && len(t.Lines) == 0 {
				t.Failed = true
				t.Lines = append(t.Lines, fmt.Sprintf("error: %v", msg.ev.err))
			}
			return a, nil
		}
		return a, nil

	case tea.KeyMsg:
		matches := a.chatSlashMatches()
		if len(matches) > 0 {
			vis := min(a.chatPopupMaxRows(), len(matches))
			switch msg.String() {
			case "up":
				a.chat.slashWin.move(-1, len(matches), vis)
				return a, nil
			case "down":
				a.chat.slashWin.move(1, len(matches), vis)
				return a, nil
			case "pgup":
				a.chat.slashWin.move(-vis, len(matches), vis)
				return a, nil
			case "pgdown":
				a.chat.slashWin.move(vis, len(matches), vis)
				return a, nil
			case "tab":
				a.chat.slashWin.clamp(len(matches), vis)
				chosen := matches[a.chat.slashWin.cursor]
				val := chosen.Name
				if chosen.NeedsArg {
					val += " "
				}
				a.chat.input.SetValue(val)
				a.chat.input.CursorEnd()
				a.chat.slashWin = listWindow{}
				return a, nil
			case "enter":
				if a.chat.busy {
					return a, nil
				}
				a.chat.slashWin.clamp(len(matches), vis)
				chosen := matches[a.chat.slashWin.cursor]
				a.chat.slashWin = listWindow{}
				if chosen.NeedsArg {
					a.chat.input.SetValue(chosen.Name + " ")
					a.chat.input.CursorEnd()
					return a, nil
				}
				a.chat.input.SetValue("")
				return a.dispatchSlashCommand(chosen.Name)
			case "esc":
				a.chat.input.SetValue("")
				a.chat.slashWin = listWindow{}
				return a, nil
			}
		}

		switch msg.String() {
		case "enter":
			if a.chat.busy {
				return a, nil
			}
			raw := strings.TrimSpace(a.chat.input.Value())
			if raw == "" {
				return a, nil
			}
			a.chat.input.SetValue("")
			a.chat.slashWin = listWindow{}
			if strings.HasPrefix(raw, "/") {
				return a.dispatchSlashCommand(raw)
			}
			switch strings.ToLower(raw) {
			case "login", "auth":
				return a, a.navigate(screenLogin)
			case "logout":
				return a.dispatchSlashCommand("/logout")
			case "commands", "help":
				return a, a.navigate(screenCommands)
			case "sessions", "logs":
				return a, a.navigate(screenSessions)
			case "agents":
				return a, a.navigate(screenAgents)
			case "home":
				return a, a.navigate(screenHome)
			case "quit", "exit":
				return a, tea.Quit
			}
			return a, a.startPromptTurn(raw)
		case "up":
			if a.chat.pinBottom {
				a.chat.scroll = a.chat.lastMaxScroll
				a.chat.pinBottom = false
			}
			if a.chat.scroll > 0 {
				a.chat.scroll--
			}
			return a, nil
		case "down":
			if !a.chat.pinBottom {
				a.chat.scroll++
				if a.chat.scroll >= a.chat.lastMaxScroll {
					a.chat.scroll = a.chat.lastMaxScroll
					a.chat.pinBottom = true
				}
			}
			return a, nil
		case "pgup":
			if a.chat.pinBottom {
				a.chat.scroll = a.chat.lastMaxScroll
				a.chat.pinBottom = false
			}
			a.chat.scroll = max(0, a.chat.scroll-8)
			return a, nil
		case "pgdown":
			if !a.chat.pinBottom {
				a.chat.scroll += 8
				if a.chat.scroll >= a.chat.lastMaxScroll {
					a.chat.scroll = a.chat.lastMaxScroll
					a.chat.pinBottom = true
				}
			}
			return a, nil
		case "esc":
			return a, a.navigate(screenHome)
		}
	}

	// Only reset slash selection when the typed text actually changes
	// (never on cursor BlinkMsg!).
	prevVal := a.chat.input.Value()
	var cmd tea.Cmd
	a.chat.input, cmd = a.chat.input.Update(msg)
	if a.chat.input.Value() != prevVal {
		a.chat.slashWin = listWindow{}
	}
	return a, cmd
}

func wrapPlainLine(line string, width int) []string {
	if width <= 4 || fastWidth(line) <= width {
		return []string{line}
	}
	var out []string
	rem := line
	for fastWidth(rem) > width {
		cut := width
		if cut > len(rem) {
			cut = len(rem)
		}
		if sp := strings.LastIndexByte(rem[:cut], ' '); sp > width/3 {
			out = append(out, rem[:sp])
			rem = strings.TrimLeft(rem[sp+1:], " ")
		} else {
			out = append(out, rem[:cut])
			rem = rem[cut:]
		}
	}
	if rem != "" {
		out = append(out, rem)
	}
	return out
}

func (a *App) viewPrompt() string {
	w := a.contentWidth()
	ag := a.activeAgentEntry()
	agentLow := strings.ToLower(ag.Name)

	watchText := fmt.Sprintf("● interleave is watching & recording %s in %s", agentLow, truncate(a.workspace, max(12, w-46)))
	if a.chat.busy {
		watchText = fmt.Sprintf("● %s running · interleave capturing trace & git diff...", agentLow)
	}
	banner := styleOK.Render(watchText)

	a.chat.input.Placeholder = fmt.Sprintf("ask %s anything, or type / for all commands...", agentLow)
	a.chat.input.Width = max(10, w-8)
	border := colBrand
	if a.chat.busy {
		border = colAmber
	}
	inputBox := lipgloss.NewStyle().
		Border(lipgloss.RoundedBorder()).
		BorderForeground(border).
		Padding(0, 1).
		Width(max(12, w-2)).
		Render(a.chat.input.View())

	matches := a.chatSlashMatches()
	popup := ""
	popupH := 0
	if len(matches) > 0 {
		popup = renderSlashPopup(matches, &a.chat.slashWin, w, a.chatPopupMaxRows())
		popupH = strings.Count(popup, "\n") + 1
	}

	// Exact vertical accounting: banner(1) + transcript(viewH) + popup(popupH) + inputBox(3) = bodyHeight
	viewH := max(3, a.bodyHeight()-4-popupH)

	var transcript string
	if len(a.chat.turns) == 0 {
		if viewH < 11 {
			compact := lipgloss.JoinVertical(lipgloss.Center,
				styleOK.Render("● connected to "+agentLow),
				styleDim.Render("type a prompt or / for all commands"),
			)
			transcript = lipgloss.Place(w, viewH, lipgloss.Center, lipgloss.Center, fitBlockWidth(compact, w))
		} else {
			hero := lipgloss.JoinVertical(lipgloss.Center,
				renderCat(smallCat(moodHappy), moodHappy),
				"",
				renderLogo(),
				"",
				styleOK.Render("● connected to "+agentLow),
				styleDim.Render("interleave is watching all records · type a prompt or / for all commands"),
			)
			transcript = lipgloss.Place(w, viewH, lipgloss.Center, lipgloss.Center, fitBlockWidth(hero, w))
		}
		a.chat.lastMaxScroll = 0
	} else {
		var rows []string
		for _, t := range a.chat.turns {
			rows = append(rows, styleBrand.Render("❯ ")+styleFgBold.Render(truncate(t.Prompt, max(10, w-3))))
			for _, ln := range t.Lines {
				for _, wrapped := range wrapPlainLine(ln, max(10, w-2)) {
					if strings.Contains(wrapped, "REDACTED") || strings.Contains(wrapped, "PASS:") {
						rows = append(rows, "  "+styleBest.Render(wrapped))
					} else if t.Failed {
						rows = append(rows, "  "+styleErr.Render(wrapped))
					} else {
						rows = append(rows, "  "+styleText.Render(wrapped))
					}
				}
			}
			if t.Running {
				rows = append(rows, "  "+styleDim.Render("..."))
			} else if t.Audit != nil {
				v := t.Audit
				// Normal prompts stay completely clean (just the agent's response).
				// Everything is still recorded & signed silently in `sessions`.
				if v.Delta.TotalChanged() > 0 {
					var parts []string
					if len(v.Delta.Created) > 0 {
						parts = append(parts, "created "+strings.Join(v.Delta.Created, ", "))
					}
					if len(v.Delta.Modified) > 0 {
						parts = append(parts, "modified "+strings.Join(v.Delta.Modified, ", "))
					}
					if len(v.Delta.Deleted) > 0 {
						parts = append(parts, "deleted "+strings.Join(v.Delta.Deleted, ", "))
					}
					rows = append(rows, "  "+styleFaint.Render(truncate(strings.Join(parts, " · "), max(10, w-4))))
					for _, dl := range v.Delta.DiffPreview {
						if strings.Contains(dl, ": +") {
							rows = append(rows, "    "+styleOK.Render(truncate(dl, max(10, w-6))))
						} else {
							rows = append(rows, "    "+styleErr.Render(truncate(dl, max(10, w-6))))
						}
					}
				}
				// Show risk / audit details ONLY when a real issue or explicit export triggered.
				for _, issue := range v.Issues {
					rows = append(rows, "  "+styleErr.Render("✗ ")+styleFg.Render(truncate(issue, max(10, w-6))))
				}
				for _, note := range v.Notes {
					rows = append(rows, "  "+styleBest.Render("• ")+styleDim.Render(truncate(note, max(10, w-6))))
				}
				if t.ShowTraced {
					rows = append(rows, "  "+styleFaint.Render("You have been traced."))
				}
			} else if t.Receipt != "" {
				rows = append(rows, "  "+styleOK.Render("● ")+styleFaint.Render(t.Receipt))
				if t.DiffInfo != "" {
					rows = append(rows, "    "+styleDim.Render(t.DiffInfo))
				}
			}
			rows = append(rows, "")
		}

		maxScroll := max(0, len(rows)-viewH)
		a.chat.lastMaxScroll = maxScroll
		if a.chat.pinBottom || a.chat.scroll > maxScroll {
			a.chat.scroll = maxScroll
		}
		end := min(len(rows), a.chat.scroll+viewH)
		slice := rows[a.chat.scroll:end]
		transcript = padLines(strings.Join(slice, "\n"), viewH)
	}

	body := banner + "\n" + transcript
	if popup != "" {
		body += "\n" + popup
	}
	body += "\n" + inputBox

	help := hints(
		hint("/", "commands"),
		hint("enter", "send"),
		hint("↑↓", "scroll"),
		hint("tab", "screens"),
		hint("^l", "login"),
		hint("^c", "quit"),
	)
	return a.chrome(agentLow+" · watching", body, help)
}
