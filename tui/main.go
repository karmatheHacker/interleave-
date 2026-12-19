package main

import (
	"fmt"
	"os"

	tea "github.com/charmbracelet/bubbletea"

	"interleave/tui/internal/tui"
)

func main() {
	cwd, err := os.Getwd()
	if err != nil {
		cwd = "."
	}
	// If invoked with a subcommand (e.g. `interleave demo hallucination`,
	// `interleave record -- codex`, `interleave verify`, `interleave inspect`),
	// execute the merged Runoscope + Interleave CLI directly.
	if handled, code := tui.RunCLI(os.Args[1:], cwd); handled {
		os.Exit(code)
	}

	app := tui.NewApp(cwd)
	p := tea.NewProgram(app, tea.WithAltScreen())
	if _, err := p.Run(); err != nil {
		fmt.Fprintf(os.Stderr, "interleave: %v\n", err)
		os.Exit(1)
	}
}
