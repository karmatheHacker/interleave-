package tui

import (
	"fmt"
	"io/fs"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

type fileStamp struct {
	Size int64
	Mod  int64
	Hash string
}

// workspaceSnapshot captures lightweight hashes of workspace files before/after
// a prompt turn so we detect ONLY the exact real-time changes made in that turn
// (even in brand-new repos with no commits yet).
type workspaceSnapshot struct {
	Root  string
	Files map[string]fileStamp
}

type TurnDelta struct {
	Created  []string
	Modified []string
	Deleted  []string
	DiffPreview []string // compact real-time +/- lines for modified/created files
}

func (d TurnDelta) TotalChanged() int {
	return len(d.Created) + len(d.Modified) + len(d.Deleted)
}

func (d TurnDelta) AllFiles() []string {
	out := make([]string, 0, d.TotalChanged())
	out = append(out, d.Created...)
	out = append(out, d.Modified...)
	out = append(out, d.Deleted...)
	return out
}

func skipDirName(name string) bool {
	switch name {
	case ".git", "node_modules", ".venv", "target", ".cache", ".interleave", ".runoscope", "dist", "build", "__pycache__":
		return true
	}
	return false
}

func takeWorkspaceSnapshot(root string) workspaceSnapshot {
	snap := workspaceSnapshot{Root: root, Files: make(map[string]fileStamp)}
	count := 0
	const maxFiles = 2500

	// Fast metadata-only walk (size + mtime) — takes <1ms with zero file reads!
	_ = filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if d.IsDir() {
			if p != root && skipDirName(d.Name()) {
				return filepath.SkipDir
			}
			return nil
		}
		if count >= maxFiles {
			return filepath.SkipAll
		}
		info, err := d.Info()
		if err != nil || !info.Mode().IsRegular() {
			return nil
		}
		rel, err := filepath.Rel(root, p)
		if err != nil {
			return nil
		}
		rel = filepath.ToSlash(rel)
		snap.Files[rel] = fileStamp{Size: info.Size(), Mod: info.ModTime().UnixNano()}
		count++
		return nil
	})
	return snap
}

func diffSnapshots(before, after workspaceSnapshot) TurnDelta {
	var delta TurnDelta
	for rel, af := range after.Files {
		bf, existed := before.Files[rel]
		if !existed {
			delta.Created = append(delta.Created, rel)
		} else if bf.Mod != af.Mod || bf.Size != af.Size {
			delta.Modified = append(delta.Modified, rel)
		}
	}
	for rel := range before.Files {
		if _, exists := after.Files[rel]; !exists {
			delta.Deleted = append(delta.Deleted, rel)
		}
	}
	sort.Strings(delta.Created)
	sort.Strings(delta.Modified)
	sort.Strings(delta.Deleted)

	// Build a crisp real-time diff preview for ONLY the files modified/created in this turn
	for _, rel := range delta.Modified {
		if len(delta.DiffPreview) >= 12 {
			break
		}
		out, err := exec.Command("git", "-C", after.Root, "diff", "--unified=0", "--", rel).Output()
		if err == nil && len(out) > 0 {
			for _, ln := range strings.Split(strings.TrimSpace(string(out)), "\n") {
				if (strings.HasPrefix(ln, "+") && !strings.HasPrefix(ln, "+++")) ||
					(strings.HasPrefix(ln, "-") && !strings.HasPrefix(ln, "---")) {
					delta.DiffPreview = append(delta.DiffPreview, rel+": "+ln)
					if len(delta.DiffPreview) >= 12 {
						break
					}
				}
			}
		}
	}
	return delta
}

type AuditVerdict struct {
	DurationS   float64
	Signed      bool
	ChainValid  bool
	Delta       TurnDelta
	Issues      []string // ONLY populated when something is genuinely wrong!
	Notes       []string // Optional extra outputs (HTML/PDF paths or timing pause flag)
}

var (
	fileMentionRe = regexp.MustCompile(`\b([A-Za-z0-9_.-]+\.(?:py|go|ts|tsx|js|jsx|rs|json|md|yaml|yml|toml|sh|css|html))\b`)
	claimEditRe   = regexp.MustCompile(`(?i)\b(i\s+(have\s+)?(fixed|patched|updated|edited|modified|created|wrote|added|refactored|changed|implemented)|applied\s+(the\s+)?fix|updated\s+[a-z0-9_.-]+\.[a-z]+)\b`)
	readOnlyRe    = regexp.MustCompile(`(?i)\b(read[- ]?only|do not modify|don't modify|without making any edits|no edits|don't change|do not edit)\b`)
	wantReportRe  = regexp.MustCompile(`(?i)\b(generate|create|open|export)\s+.*\b(html|timeline|report)\b`)
	wantPDFRe     = regexp.MustCompile(`(?i)\b(generate|create|export|make)\s+.*\bpdf\b`)
)

// runAutoAudit evaluates ONLY what actually happened during THIS prompt turn:
// real-time workspace file changes, genuine process/secret risks, hallucinated
// edits, read-only violations, and unusual timing pauses.
func (a *App) runAutoAudit(prompt string, responseLines []string, rec *SessionRecord, delta TurnDelta, elapsed time.Duration) AuditVerdict {
	v := AuditVerdict{
		DurationS:  elapsed.Seconds(),
		Delta:      delta,
		ChainValid: true,
	}
	if rec != nil {
		v.ChainValid = rec.HashChainValid
		v.Signed = rec.Signed
	}

	// 1. Only flag hash chain if it actually failed
	if rec != nil && !rec.HashChainValid {
		v.Issues = append(v.Issues, "hash chain invalid (trace tampered or truncated)")
	}

	// 2. Only flag non-zero exit if the command actually failed
	if rec != nil && rec.HasExit && rec.ExitCode != 0 {
		v.Issues = append(v.Issues, fmt.Sprintf("command exited with code %d", rec.ExitCode))
	}

	// 3. Only flag REAL turn risks (secret leaks in stdout/stderr/new diff, or
	// genuine dangerous commands in the prompt — never benign wrapper flags).
	if rec != nil {
		for _, rf := range rec.RiskDetails {
			if rf.Kind == "git.diff" && !turnDeltaAddedSecret(delta) {
				continue
			}
			if rf.Kind == "policy.preflight" && !riskyPromptRe.MatchString(prompt) {
				continue
			}
			label := rf.Rule
			if label == "" {
				label = rf.Message
			}
			if label == "" {
				label = "security/secret finding"
			}
			v.Issues = append(v.Issues, fmt.Sprintf("risk detected (%s)", label))
		}
	}

	// 4. Real-time claim vs. disk diff verification
	fullResp := strings.Join(responseLines, "\n")
	changedSet := map[string]bool{}
	for _, f := range delta.AllFiles() {
		changedSet[strings.ToLower(f)] = true
		changedSet[strings.ToLower(filepath.Base(f))] = true
	}

	if readOnlyRe.MatchString(prompt) && delta.TotalChanged() > 0 {
		v.Issues = append(v.Issues, fmt.Sprintf("read-only violation: modified %s despite read-only prompt", strings.Join(delta.AllFiles(), ", ")))
	} else if !readOnlyRe.MatchString(prompt) && claimEditRe.MatchString(fullResp) {
		mentioned := fileMentionRe.FindAllStringSubmatch(fullResp, -1)
		seen := map[string]bool{}
		var missing []string
		for _, m := range mentioned {
			fname := m[1]
			low := strings.ToLower(fname)
			if seen[low] {
				continue
			}
			seen[low] = true
			if !changedSet[low] {
				missing = append(missing, fname)
			}
		}
		if delta.TotalChanged() == 0 {
			v.Issues = append(v.Issues, "hallucination: agent claimed file edits, but 0 files changed on disk")
		} else if len(missing) > 0 {
			v.Issues = append(v.Issues, fmt.Sprintf("claim mismatch: agent cited %s, but disk diff only changed [%s]", strings.Join(missing, ", "), strings.Join(delta.AllFiles(), ", ")))
		}
	}

	// 5. Interleave timing flag — ONLY show when an unusual >= 16.45s pause occurred
	if rec != nil {
		if maxGap := maxLogGapSeconds(rec.Logs); maxGap >= 16.45 {
			v.Notes = append(v.Notes, fmt.Sprintf("pause flagged: %.1fs gap (>= 16.45s cutoff) — check independent records", maxGap))
		}
	}

	// 6. Explicit prompt-requested exports only
	if rec != nil && wantReportRe.MatchString(prompt) && a.runoscopeBin != "" {
		outHTML := strings.TrimSuffix(rec.TracePath, ".runo.jsonl") + ".html"
		if err := exec.Command(a.runoscopeBin, "report", rec.TracePath, "-o", outHTML).Run(); err == nil {
			v.Notes = append(v.Notes, "html report: "+outHTML)
		}
	}
	if rec != nil && wantPDFRe.MatchString(prompt) {
		root := findProjectRoot(a.workspace)
		outPDF := strings.TrimSuffix(rec.TracePath, ".runo.jsonl") + "-audit.pdf"
		if err := exportTracePDF(root, a.runoscopeBin, a.homeDir, rec.TracePath, outPDF); err == nil {
			v.Notes = append(v.Notes, "audit pdf: "+outPDF)
		}
	}

	return v
}

var (
	turnSecretRe  = regexp.MustCompile(`(?i)(sk-[a-z0-9_-]{12,}|ghp_[a-z0-9]{20,}|AKIA[0-9A-Z]{16}|(api_key|secret|password|token)\s*[:=]\s*["']?[A-Za-z0-9_\-]{12,})`)
	riskyPromptRe = regexp.MustCompile(`(?i)(\brm\s+-rf\b|\bcurl\b.*\|\s*(sh|bash|zsh)|\bchmod\s+-R\s+777\b|\bdd\s+if=|\bshutdown\b|\.ssh/id_|api[_-]?key|secret|credential|password|token)`)
)

func turnDeltaAddedSecret(delta TurnDelta) bool {
	for _, ln := range delta.DiffPreview {
		if strings.Contains(ln, ": +") && turnSecretRe.MatchString(ln) {
			return true
		}
	}
	return false
}

func maxLogGapSeconds(logs []LogEntry) float64 {
	var prev time.Time
	var hasPrev bool
	maxGap := 0.0
	for _, entry := range logs {
		ts := strings.Replace(entry.Timestamp, "Z", "+00:00", 1)
		t, err := time.Parse(time.RFC3339Nano, ts)
		if err != nil {
			continue
		}
		if hasPrev {
			if d := t.Sub(prev).Seconds(); d > maxGap {
				maxGap = d
			}
		}
		prev = t
		hasPrev = true
	}
	return maxGap
}
