package tui

import (
	"strings"
	"time"
)

type mood int

const (
	moodSleeping mood = iota
	moodCurious
	moodBusy
	moodHappy
)

func smallCat(m mood) []string {
	face := "-.-"
	switch m {
	case moodCurious:
		face = "o.o"
	case moodBusy:
		face = ">.<"
	case moodHappy:
		face = "^.^"
	}
	return []string{
		` /\_/\`,
		`( ` + face + ` )`,
		` > ^ <`,
	}
}

func renderCat(lines []string, m mood) string {
	catLines := append([]string(nil), lines...)
	if m == moodSleeping && len(catLines) > 0 {
		catLines[0] += "  ~ z Z"
	}
	w := 0
	for _, l := range catLines {
		if len(l) > w {
			w = len(l)
		}
	}
	for i, l := range catLines {
		catLines[i] = l + strings.Repeat(" ", w-len(l))
	}
	return styleDim.Render(strings.Join(catLines, "\n"))
}

func cozyGreeting() string {
	switch h := time.Now().Hour(); {
	case h < 5:
		return "still up?"
	case h < 12:
		return "good morning"
	case h < 18:
		return "good afternoon"
	case h < 22:
		return "good evening"
	default:
		return "good night"
	}
}
