package tui

import (
	"strings"
	"sync/atomic"

	"github.com/charmbracelet/lipgloss"
	"github.com/charmbracelet/x/ansi"
	"github.com/muesli/termenv"
)

// Palette: a restrained dark terminal theme with one soft green accent,
// layered grays, and calm semantic colors.
var (
	colBrand  = lipgloss.AdaptiveColor{Light: "28", Dark: "114"} // soft green - the accent
	colBrand2 = lipgloss.AdaptiveColor{Light: "29", Dark: "108"} // sage green - secondary
	colFg     = lipgloss.AdaptiveColor{Light: "234", Dark: "253"}
	colText   = lipgloss.AdaptiveColor{Light: "238", Dark: "250"}
	colMuted  = lipgloss.AdaptiveColor{Light: "242", Dark: "245"}
	colFaint  = lipgloss.AdaptiveColor{Light: "240", Dark: "240"}
	colBorder = lipgloss.AdaptiveColor{Light: "244", Dark: "238"}
	colSel    = lipgloss.AdaptiveColor{Light: "151", Dark: "23"}  // sage / teal selection background
	colGreen  = lipgloss.AdaptiveColor{Light: "28", Dark: "114"}  // healthy / valid
	colAmber  = lipgloss.AdaptiveColor{Light: "130", Dark: "179"} // caution / risks
	colRose   = lipgloss.AdaptiveColor{Light: "124", Dark: "174"} // error / tampered
	colBlue   = lipgloss.AdaptiveColor{Light: "25", Dark: "111"}
	colViolet = lipgloss.AdaptiveColor{Light: "91", Dark: "176"}
)

var (
	styleBrand  = lipgloss.NewStyle().Bold(true).Foreground(colBrand)
	styleTitle  = lipgloss.NewStyle().Bold(true).Foreground(colBrand)
	styleFg     = lipgloss.NewStyle().Foreground(colFg)
	styleFgBold = lipgloss.NewStyle().Foreground(colFg).Bold(true)
	styleText   = lipgloss.NewStyle().Foreground(colText)
	styleDim    = lipgloss.NewStyle().Foreground(colMuted)
	styleFaint  = lipgloss.NewStyle().Foreground(colFaint)
	styleRule   = lipgloss.NewStyle().Foreground(colBorder)

	styleSelected = lipgloss.NewStyle().Background(colSel).Foreground(colFg).Bold(true)
	styleErr      = lipgloss.NewStyle().Foreground(colRose).Bold(true)
	styleOK       = lipgloss.NewStyle().Foreground(colGreen)
	styleBest     = lipgloss.NewStyle().Foreground(colAmber).Bold(true)
	styleStateTag = lipgloss.NewStyle().Foreground(colBlue)

	styleKey   = lipgloss.NewStyle().Foreground(colBrand2)
	styleKeyLb = lipgloss.NewStyle().Foreground(colMuted)
)

var (
	styleDotGood = lipgloss.NewStyle().Foreground(colGreen)
	styleDotMid  = lipgloss.NewStyle().Foreground(colAmber)
	styleDotBad  = lipgloss.NewStyle().Foreground(colRose)
)

func statusDot(ok bool, warn bool) string {
	if !ok {
		return styleDotBad.Render("●")
	}
	if warn {
		return styleDotMid.Render("●")
	}
	return styleDotGood.Render("●")
}

// interleaveLogo is a clean, flat half-block wordmark with a top-to-bottom
// mint-to-forest green gradient.
var interleaveLogo = []string{
	`▀█▀ █▄ █ ▀█▀ █▀▀ █▀█ █   █▀▀ ▄▀█ █ █ █▀▀`,
	` █  █ ▀█  █  █▀▀ █▀▄ █   █▀▀ █▀█ ▀▄▀ █▀▀`,
	`▀▀▀ ▀  ▀  ▀  ▀▀▀ ▀ ▀ ▀▀▀ ▀▀▀ ▀ ▀  ▀  ▀▀▀`,
}

// logoGradient tints the wordmark top-to-bottom: pale mint down through sage
// to deep forest green.
var logoGradient = []lipgloss.TerminalColor{
	lipgloss.AdaptiveColor{Light: "22", Dark: "157"},
	lipgloss.AdaptiveColor{Light: "28", Dark: "151"},
	lipgloss.AdaptiveColor{Light: "29", Dark: "114"},
	lipgloss.AdaptiveColor{Light: "35", Dark: "108"},
	lipgloss.AdaptiveColor{Light: "64", Dark: "72"},
	lipgloss.AdaptiveColor{Light: "65", Dark: "65"},
}

type logoCacheEntry struct {
	profile termenv.Profile
	dark    bool
	out     string
}

var cachedLogo atomic.Pointer[logoCacheEntry]

func renderLogo() string {
	profile := lipgloss.ColorProfile()
	dark := lipgloss.HasDarkBackground()
	if c := cachedLogo.Load(); c != nil && c.profile == profile && c.dark == dark {
		return c.out
	}
	n := len(interleaveLogo)
	lines := make([]string, n)
	for i, l := range interleaveLogo {
		idx := 0
		if n > 1 {
			idx = i * (len(logoGradient) - 1) / (n - 1)
		}
		lines[i] = lipgloss.NewStyle().Bold(true).Foreground(logoGradient[idx]).Render(l)
	}
	out := strings.Join(lines, "\n")
	cachedLogo.Store(&logoCacheEntry{profile: profile, dark: dark, out: out})
	return out
}

var (
	spacesBuf = strings.Repeat(" ", 256)
	ruleBuf   = strings.Repeat("─", 256)
)

func repeatSpace(n int) string {
	if n <= 0 {
		return ""
	}
	if n <= len(spacesBuf) {
		return spacesBuf[:n]
	}
	return strings.Repeat(" ", n)
}

func repeatRule(n int) string {
	if n <= 0 {
		return ""
	}
	if n*3 <= len(ruleBuf) {
		return ruleBuf[:n*3]
	}
	return strings.Repeat("─", n)
}

func asciiWidth(s string) (int, bool) {
	for i := 0; i < len(s); i++ {
		b := s[i]
		if b < 0x20 || b >= 0x7f {
			return 0, false
		}
	}
	return len(s), true
}

func fastWidth(s string) int {
	if n, ok := asciiWidth(s); ok {
		return n
	}
	return lipgloss.Width(s)
}

func truncate(s string, w int) string {
	if w <= 0 {
		return ""
	}
	if n, ok := asciiWidth(s); ok {
		if n <= w {
			return s
		}
		if w == 1 {
			return s[:1]
		}
		return s[:w-1] + "…"
	}
	if lipgloss.Width(s) <= w {
		return s
	}
	if w == 1 {
		return ansi.Truncate(s, 1, "")
	}
	return ansi.Truncate(s, w, "…")
}

func fitPadRight(s string, w int) string {
	if w <= 0 {
		return ""
	}
	if n, ok := asciiWidth(s); ok {
		if n == w {
			return s
		}
		if n < w {
			return s + repeatSpace(w-n)
		}
		if w == 1 {
			return s[:1]
		}
		return s[:w-1] + "…"
	}
	cw := lipgloss.Width(s)
	if cw == w {
		return s
	}
	if cw < w {
		return s + repeatSpace(w-cw)
	}
	if w == 1 {
		s = ansi.Truncate(s, 1, "")
	} else {
		s = ansi.Truncate(s, w, "…")
	}
	if gap := w - lipgloss.Width(s); gap > 0 {
		return s + repeatSpace(gap)
	}
	return s
}

func fitPadLeft(s string, w int) string {
	if w <= 0 {
		return ""
	}
	if n, ok := asciiWidth(s); ok {
		if n == w {
			return s
		}
		if n < w {
			return repeatSpace(w-n) + s
		}
		if w == 1 {
			return s[:1]
		}
		return s[:w-1] + "…"
	}
	cw := lipgloss.Width(s)
	if cw == w {
		return s
	}
	if cw < w {
		return repeatSpace(w-cw) + s
	}
	if w == 1 {
		s = ansi.Truncate(s, 1, "")
	} else {
		s = ansi.Truncate(s, w, "…")
	}
	if gap := w - lipgloss.Width(s); gap > 0 {
		return repeatSpace(gap) + s
	}
	return s
}
