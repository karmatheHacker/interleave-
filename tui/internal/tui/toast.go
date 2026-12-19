package tui

import (
	"time"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

const (
	toastQuick = 1800 * time.Millisecond
	toastLong  = 3200 * time.Millisecond
)

type toastTone int

const (
	toastOK toastTone = iota
	toastWarn
)

type toastState struct {
	text string
	tone toastTone
	gen  int
}

type clearToastMsg struct {
	gen int
}

func clearToastCmd(gen int, dwell time.Duration) tea.Cmd {
	return tea.Tick(dwell, func(time.Time) tea.Msg {
		return clearToastMsg{gen: gen}
	})
}

func (a *App) showToast(text string, tone toastTone, dwell time.Duration) tea.Cmd {
	a.toast.text = text
	a.toast.tone = tone
	a.toast.gen++
	return clearToastCmd(a.toast.gen, dwell)
}

var (
	styleToastOK   = lipgloss.NewStyle().Border(lipgloss.RoundedBorder()).BorderForeground(colBrand).Padding(0, 2)
	styleToastWarn = lipgloss.NewStyle().Border(lipgloss.RoundedBorder()).BorderForeground(colAmber).Padding(0, 2)
)

func toastBox(t toastState) string {
	if t.tone == toastWarn {
		return styleToastWarn.Render(styleBest.Render(t.text))
	}
	return styleToastOK.Render(styleOK.Render(t.text))
}
