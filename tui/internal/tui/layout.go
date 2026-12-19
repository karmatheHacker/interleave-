package tui

import (
	"strings"

	"github.com/charmbracelet/x/ansi"
)

// maxContentWidth caps the centered column so wide terminals get real margins
// instead of edge-to-edge text.
const maxContentWidth = 118

func (a *App) termWidth() int {
	if a.width <= 0 {
		return 100
	}
	return a.width
}

func (a *App) termHeight() int {
	if a.height <= 0 {
		return 30
	}
	return a.height
}

func (a *App) contentWidth() int {
	tw := a.termWidth()
	w := tw - 8
	if tw < 48 {
		w = tw
	}
	if w > maxContentWidth {
		w = maxContentWidth
	}
	if w < 1 {
		w = 1
	}
	return w
}

func (a *App) bodyHeight() int {
	h := a.termHeight() - 4
	if a.screen == screenHome {
		h += 2 // home has its own wordmark; no duplicate header bar
	}
	if h < 1 {
		h = 1
	}
	return h
}

func (a *App) center(block string) string {
	pad := (a.termWidth() - a.contentWidth()) / 2
	if pad <= 0 {
		return block
	}
	prefix := repeatSpace(pad)
	lineCount := strings.Count(block, "\n") + 1
	var b strings.Builder
	b.Grow(len(block) + lineCount*pad)
	start := 0
	for {
		idx := strings.IndexByte(block[start:], '\n')
		b.WriteString(prefix)
		if idx < 0 {
			b.WriteString(block[start:])
			break
		}
		b.WriteString(block[start : start+idx+1])
		start += idx + 1
	}
	return b.String()
}

func rule(w int) string {
	if w < 1 {
		return ""
	}
	return styleRule.Render(repeatRule(w))
}

func padRight(s string, w int) string {
	if gap := w - fastWidth(s); gap > 0 {
		return s + repeatSpace(gap)
	}
	return s
}

func padLeft(s string, w int) string {
	if gap := w - fastWidth(s); gap > 0 {
		return repeatSpace(gap) + s
	}
	return s
}

func padLines(s string, n int) string {
	if n <= 0 {
		return ""
	}
	newlines := strings.Count(s, "\n")
	lines := newlines + 1
	if lines == n {
		return s
	}
	if lines < n {
		var b strings.Builder
		b.Grow(len(s) + (n - lines))
		b.WriteString(s)
		for i := lines; i < n; i++ {
			b.WriteByte('\n')
		}
		return b.String()
	}
	pos := 0
	for seen := 0; seen < n; seen++ {
		idx := strings.IndexByte(s[pos:], '\n')
		if idx < 0 {
			return s
		}
		if seen == n-1 {
			return s[:pos+idx]
		}
		pos += idx + 1
	}
	return s
}

func fitBlockWidth(s string, w int) string {
	allFit := true
	for start := 0; ; {
		idx := strings.IndexByte(s[start:], '\n')
		var line string
		if idx < 0 {
			line = s[start:]
		} else {
			line = s[start : start+idx]
		}
		if fastWidth(line) > w {
			allFit = false
			break
		}
		if idx < 0 {
			break
		}
		start += idx + 1
	}
	if allFit {
		return s
	}
	var b strings.Builder
	b.Grow(len(s))
	for start := 0; ; {
		idx := strings.IndexByte(s[start:], '\n')
		if idx < 0 {
			b.WriteString(truncate(s[start:], w))
			break
		}
		b.WriteString(truncate(s[start:start+idx], w))
		b.WriteByte('\n')
		start += idx + 1
	}
	return b.String()
}

func (a *App) headerBar(context string) string {
	w := a.contentWidth()
	left := styleBrand.Render("interleave") + styleFaint.Render(" · ") + styleDim.Render(context)
	right := a.sessionChip()
	if right == "" || w < 16 {
		return fitPadRight(left, w) + "\n" + rule(w)
	}
	right = truncate(right, max(1, w-12))
	rw := fastWidth(right)
	left = truncate(left, max(1, w-rw-2))
	lw := fastWidth(left)
	gap := max(2, w-lw-rw)
	return left + repeatSpace(gap) + right + "\n" + rule(w)
}

func (a *App) footerLine(width int, help, right string) string {
	if width < 1 {
		return ""
	}
	line := help
	if a.errText != "" {
		line = styleErr.Render(a.errText)
		right = ""
	}
	if right == "" {
		return fitPadRight(line, width)
	}
	right = truncate(right, max(1, width/2))
	rw := fastWidth(right)
	line = truncate(line, max(0, width-rw-1))
	lw := fastWidth(line)
	gap := max(1, width-lw-rw)
	return truncate(line+repeatSpace(gap)+right, width)
}

func (a *App) footerBar(help string) string {
	w := a.contentWidth()
	return rule(w) + "\n" + a.footerLine(w, help, a.footerTail())
}

func (a *App) footerTail() string {
	if a.screen == screenHome {
		if chip := a.sessionChip(); chip != "" {
			return chip + styleFaint.Render(" · ") + styleFaint.Render(cozyGreeting())
		}
		return styleFaint.Render(cozyGreeting())
	}
	return styleFaint.Render(cozyGreeting())
}

func (a *App) chrome(context, body, help string) string {
	body = fitBlockWidth(body, a.contentWidth())
	body = padLines(body, a.bodyHeight())
	if a.toast.text != "" {
		body = overlayBottomRight(body, toastBox(a.toast), a.contentWidth())
		body = fitBlockWidth(body, a.contentWidth())
	}
	col := body + "\n" + a.footerBar(help)
	if a.screen != screenHome {
		col = a.headerBar(context) + "\n" + col
	}
	return a.center(col)
}

func overlayBottomRight(body, box string, width int) string {
	bodyLines := strings.Split(body, "\n")
	boxLines := strings.Split(box, "\n")
	bh := len(boxLines)
	if bh == 0 || len(bodyLines) < bh {
		return body
	}
	bw := 0
	for _, bl := range boxLines {
		if w := fastWidth(bl); w > bw {
			bw = w
		}
	}
	if bw >= width {
		return body
	}
	startRow := len(bodyLines) - bh
	col := width - bw
	for i, bl := range boxLines {
		row := startRow + i
		left := ansi.Truncate(bodyLines[row], col, "")
		if gap := col - fastWidth(left); gap > 0 {
			left += repeatSpace(gap)
		}
		bodyLines[row] = left + bl
	}
	return strings.Join(bodyLines, "\n")
}

func hint(key, label string) string {
	return styleKey.Render(key) + " " + styleKeyLb.Render(label)
}

func hints(parts ...string) string {
	return strings.Join(parts, styleFaint.Render("   "))
}
