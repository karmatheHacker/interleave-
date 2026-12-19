package tui

import (
	"strings"

	"github.com/charmbracelet/x/ansi"
)

type listWindow struct {
	cursor int
	offset int
}

func (w *listWindow) move(delta, total, visible int) {
	w.cursor += delta
	w.clamp(total, visible)
}

func (w *listWindow) clamp(total, visible int) (start, end int) {
	if visible < 1 {
		visible = 1
	}
	if total <= 0 {
		w.cursor, w.offset = 0, 0
		return 0, 0
	}
	w.cursor = max(0, min(total-1, w.cursor))
	if w.cursor < w.offset {
		w.offset = w.cursor
	}
	if w.cursor >= w.offset+visible {
		w.offset = w.cursor - visible + 1
	}
	w.offset = max(0, min(w.offset, max(0, total-visible)))
	return w.offset, min(total, w.offset+visible)
}

func renderWindow(w *listWindow, total, visible, width int, render func(i int, selected bool) string) string {
	start, end := w.clamp(total, visible)
	rowWidth := max(0, width-1)
	var b strings.Builder
	b.Grow(visible * (width + 24))
	rowsWritten := 0
	for i := start; i < end; i++ {
		if rowsWritten > 0 {
			b.WriteByte('\n')
		}
		selected := i == w.cursor
		content := render(i, selected)
		if selected {
			if strings.IndexByte(content, '\x1b') >= 0 {
				content = ansi.Strip(content)
			}
			b.WriteString(styleSelected.Render("▍" + fitPadRight(content, rowWidth)))
		} else {
			b.WriteByte(' ')
			b.WriteString(fitPadRight(content, rowWidth))
		}
		rowsWritten++
	}
	for rowsWritten < visible {
		if rowsWritten > 0 {
			b.WriteByte('\n')
		}
		rowsWritten++
	}
	return b.String()
}
