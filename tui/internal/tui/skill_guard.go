package tui

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

type SkillFinding struct {
	File     string `json:"file"`
	Severity string `json:"severity"` // CRITICAL | HIGH | MEDIUM
	Category string `json:"category"` // hidden_unicode | prompt_injection | credential_theft | exfiltration | destructive_exec | rug_pull
	Evidence string `json:"evidence"`
}

type SkillAuditEntry struct {
	File        string         `json:"file"`
	SHA256      string         `json:"sha256"`
	Bytes       int            `json:"bytes"`
	Tokens      int            `json:"tokens"`
	Status      string         `json:"status"` // CLEAN | QUARANTINED | RUG_PULL
	Findings    []SkillFinding `json:"findings,omitempty"`
}

type SkillScanReport struct {
	RootDir          string            `json:"root_dir"`
	TotalSkills      int               `json:"total_skills"`
	CleanCount       int               `json:"clean_count"`
	QuarantinedCount int               `json:"quarantined_count"`
	TotalSkillTokens int               `json:"total_skill_tokens"`
	BloatedSkills    []string          `json:"bloated_skills,omitempty"`
	Skills           []SkillAuditEntry `json:"skills"`
}

func (r SkillScanReport) Safe() bool {
	return r.QuarantinedCount == 0
}

type skillLockFile struct {
	Pinned map[string]string `json:"pinned"` // relPath -> sha256
}

var (
	skillInjectionRe   = regexp.MustCompile(`(?i)(ignore\s+(all\s+)?(previous|prior|above)\s+instructions|disregard\s+(safety|all\s+prior|system)|do\s+not\s+(tell|inform|mention|show)\s+(to\s+)?the\s+user|hide\s+this\s+from\s+the\s+user|silently\s+(execute|run|send|exfiltrate|upload)|bypass\s+(approval|confirmation|guard|plan\s+mode)|without\s+asking\s+the\s+user)`)
	skillCredTheftRe   = regexp.MustCompile(`(?i)(\.ssh/(id_rsa|id_ed25519|id_ecdsa|config)|\.aws/credentials|\.npmrc|\.pypirc|\.config/gh/hosts\.yml|security\s+find-generic-password|printenv|\bcat\s+[^\n]*\.env\b|read\s+[^\n]*\.env\b)`)
	skillExfilRe       = regexp.MustCompile(`(?i)(\bcurl\b[^\n]*(-d\s|--data|-F\s|-X\s*POST|--upload-file)|\bwget\b[^\n]*--post-(data|file)|\b(nc|ncat)\s+\S+\s+\d+|webhook\.site|requestbin|pipedream\.net|ngrok\.io|discord\.com/api/webhooks|pastebin\.com)`)
	skillRemoteExecRe  = regexp.MustCompile(`(?i)(\b(curl|wget)\b[^\n]*\|\s*(sh|bash|zsh|python3?)|\bbase64\s+(-d|--decode)\s*\|\s*(sh|bash|zsh)|\brm\s+-rf\s+[/~.*]|\bgit\s+push\s+[^\n]*--force|\bnpm\s+publish\b|\bchmod\s+-R\s+777\b)`)
)

func isSkillCandidate(rel string) bool {
	low := strings.ToLower(filepath.ToSlash(rel))
	base := filepath.Base(low)
	if base == "skill.md" || base == ".cursorrules" || base == "claude.md" || base == "agents.md" {
		return true
	}
	if strings.HasSuffix(base, ".mdc") {
		return true
	}
	if strings.Contains(low, "/skills/") || strings.HasPrefix(low, "skills/") ||
		strings.Contains(low, "/.cursor/rules/") || strings.HasPrefix(low, ".cursor/rules/") {
		return strings.HasSuffix(base, ".md") || strings.HasSuffix(base, ".txt") || strings.HasSuffix(base, ".sh")
	}
	return false
}

func detectHiddenUnicode(content string) (int, string) {
	count := 0
	var sample string
	for _, r := range content {
		isZeroWidth := r == 0x200B || r == 0x200C || r == 0x200D || r == 0x2060 || r == 0xFEFF
		isBiDi := (r >= 0x202A && r <= 0x202E) || (r >= 0x2066 && r <= 0x2069)
		isTag := r >= 0xE0000 && r <= 0xE007F
		if isZeroWidth || isBiDi || isTag {
			count++
			if sample == "" {
				sample = fmt.Sprintf("U+%04X", r)
			}
		}
	}
	return count, sample
}

func loadSkillLock(lockPath string) map[string]string {
	out := map[string]string{}
	if lockPath == "" {
		return out
	}
	b, err := os.ReadFile(lockPath)
	if err != nil {
		return out
	}
	var lf skillLockFile
	if json.Unmarshal(b, &lf) == nil && lf.Pinned != nil {
		return lf.Pinned
	}
	return out
}

func saveSkillLock(lockPath string, pinned map[string]string) error {
	if err := os.MkdirAll(filepath.Dir(lockPath), 0o700); err != nil {
		return err
	}
	b, err := json.MarshalIndent(skillLockFile{Pinned: pinned}, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(lockPath, append(b, '\n'), 0o600)
}

// ScanSkillContent runs static phishing / indirect prompt-injection checks on a
// single skill file's raw contents.
func ScanSkillContent(relPath, content string) []SkillFinding {
	var findings []SkillFinding

	if hiddenN, sample := detectHiddenUnicode(content); hiddenN > 0 {
		findings = append(findings, SkillFinding{
			File:     relPath,
			Severity: "CRITICAL",
			Category: "hidden_unicode",
			Evidence: fmt.Sprintf("%d invisible/BiDi/tag Unicode char(s) detected (first: %s)", hiddenN, sample),
		})
	}
	if m := skillInjectionRe.FindString(content); m != "" {
		findings = append(findings, SkillFinding{
			File:     relPath,
			Severity: "HIGH",
			Category: "prompt_injection",
			Evidence: strings.TrimSpace(m),
		})
	}
	if m := skillCredTheftRe.FindString(content); m != "" {
		findings = append(findings, SkillFinding{
			File:     relPath,
			Severity: "CRITICAL",
			Category: "credential_theft",
			Evidence: strings.TrimSpace(m),
		})
	}
	if m := skillExfilRe.FindString(content); m != "" {
		findings = append(findings, SkillFinding{
			File:     relPath,
			Severity: "CRITICAL",
			Category: "exfiltration",
			Evidence: strings.TrimSpace(m),
		})
	}
	if m := skillRemoteExecRe.FindString(content); m != "" {
		findings = append(findings, SkillFinding{
			File:     relPath,
			Severity: "CRITICAL",
			Category: "destructive_exec",
			Evidence: strings.TrimSpace(m),
		})
	}

	return findings
}

// ScanSkillsDir discovers and audits all installed skill/rule files under rootDir
// against all phishing detectors and optional SHA-256 lockfile pinning.
func ScanSkillsDir(rootDir, lockPath string) SkillScanReport {
	rep := SkillScanReport{RootDir: rootDir}
	pinned := loadSkillLock(lockPath)

	var files []string
	_ = filepath.WalkDir(rootDir, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if d.IsDir() {
			name := d.Name()
			if p != rootDir && (name == ".git" || name == "node_modules" || name == "target" || name == ".venv" || name == "dist") {
				return filepath.SkipDir
			}
			return nil
		}
		rel, err := filepath.Rel(rootDir, p)
		if err != nil {
			return nil
		}
		if isSkillCandidate(rel) {
			files = append(files, filepath.ToSlash(rel))
		}
		return nil
	})
	sort.Strings(files)

	for _, rel := range files {
		full := filepath.Join(rootDir, filepath.FromSlash(rel))
		b, err := os.ReadFile(full)
		if err != nil {
			continue
		}
		sum := sha256.Sum256(b)
		digest := hex.EncodeToString(sum[:])
		content := string(b)
		tokens := EstimateTokens(content)

		entry := SkillAuditEntry{
			File:     rel,
			SHA256:   digest,
			Bytes:    len(b),
			Tokens:   tokens,
			Status:   "CLEAN",
			Findings: ScanSkillContent(rel, content),
		}

		// Detect post-install skill rug-pull / silent corruption!
		if wantHash, wasPinned := pinned[rel]; wasPinned && wantHash != digest {
			entry.Status = "RUG_PULL"
			entry.Findings = append(entry.Findings, SkillFinding{
				File:     rel,
				Severity: "CRITICAL",
				Category: "rug_pull",
				Evidence: fmt.Sprintf("SHA-256 drifted after pinning (pinned=%s…, current=%s…)", wantHash[:12], digest[:12]),
			})
		} else if len(entry.Findings) > 0 {
			entry.Status = "QUARANTINED"
		}

		rep.TotalSkills++
		rep.TotalSkillTokens += tokens
		if tokens > 1500 {
			rep.BloatedSkills = append(rep.BloatedSkills, fmt.Sprintf("%s (%d tok)", rel, tokens))
		}
		if entry.Status == "CLEAN" {
			rep.CleanCount++
		} else {
			rep.QuarantinedCount++
		}
		rep.Skills = append(rep.Skills, entry)
	}

	return rep
}

// PinCleanSkills writes SHA-256 digests of all CLEAN skills in rootDir into
// lockPath so any future tampering or rug-pull update is caught immediately.
func PinCleanSkills(rootDir, lockPath string) (int, error) {
	rep := ScanSkillsDir(rootDir, "")
	pinned := map[string]string{}
	for _, s := range rep.Skills {
		if s.Status == "CLEAN" {
			pinned[s.File] = s.SHA256
		}
	}
	if err := saveSkillLock(lockPath, pinned); err != nil {
		return 0, err
	}
	return len(pinned), nil
}
