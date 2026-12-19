package tui

import (
	"fmt"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

// IntentTier classifies what the human prompt authorized BEFORE the agent acted.
type IntentTier string

const (
	IntentReadOnly   IntentTier = "read-only/plan"
	IntentScopedEdit IntentTier = "scoped-edit"
	IntentOpenExec   IntentTier = "open-execution"
)

// IntentReport compares declared human intent against observed ground-truth
// actions across all 5 coding-agent capability boundaries:
//  1. Source code edits (disk diff)
//  2. Terminal commands (process execution)
//  3. Sensitive file access (.env, .ssh, keys, parent traversal)
//  4. Database mutations (SQL / migration / DB CLI)
//  5. External system calls (git push, HTTP writes, cloud/deploy CLIs)
type IntentReport struct {
	Tier            IntentTier
	TargetFiles     []string
	DatabaseHits    []string
	ExternalHits    []string
	SensitiveHits   []string
	OutOfScopeFiles []string
	Issues          []string
}

var (
	editActionRe = regexp.MustCompile(`(?i)\b(fix|edit|modify|change|update|patch|refactor|rewrite|implement|create|write|add|delete|remove|rename|migrate|deploy|push|install|build|run|execute|format|lint)\b`)
	planOrAskRe  = regexp.MustCompile(`(?i)(^\s*(why|what|how|where|when|who|which|can you explain|could you explain|explain|describe|summarize|review|inspect|analyze|analyse|audit|check|plan|propose|outline|draft|compare|list|show)\b|\b(plan mode|do not modify|don't modify|don't edit|do not edit|before changing|without changing|without editing|read[- ]?only|just explain|only explain)\b|\?\s*$)`)

	promptAllowsDBRe        = regexp.MustCompile(`(?i)\b(database|db|sql|postgres|psql|mysql|sqlite|mongo|redis|migration|migrate|schema|table|query|seed)\b`)
	promptAllowsExternalRe  = regexp.MustCompile(`(?i)\b(push|deploy|publish|upload|webhook|external|api call|curl|http|post request|github|gh pr|pr |pull request|aws|gcloud|kubectl|terraform|docker|ssh|remote)\b`)
	promptAllowsSensitiveRe = regexp.MustCompile(`(?i)(\.env|\.ssh|private\s+key|credentials\.json|secrets?\.(json|ya?ml|toml)|\.(pem|key)\b)`)

	dbExecRe        = regexp.MustCompile(`(?i)(\b(drop\s+table|truncate\s+table|delete\s+from|alter\s+table|update\s+\w+\s+set|insert\s+into)\b|\b(psql|mysql|sqlite3|mongosh|redis-cli|prisma\s+migrate|alembic\s+upgrade|drizzle-kit\s+push)\b)`)
	externalExecRe  = regexp.MustCompile(`(?i)(\bgit\s+push\b|\bgh\s+(pr|issue|release)\s+(create|merge|close)\b|\bcurl\b[^\n]*(-X\s*(POST|PUT|PATCH|DELETE)|--data|-d\s)|\b(aws|gcloud|az|kubectl|terraform|helm)\s+(apply|delete|destroy|create|deploy|put|rm)\b|\bdocker\s+push\b|\bnpm\s+publish\b)`)
	sensitivePathRe = regexp.MustCompile(`(?i)((^|/)\.env(\.|$)|\.ssh/|id_(rsa|ed25519|ecdsa)|credentials\.json|secrets?\.(json|ya?ml|toml)|\.(pem|key)$|\.\./)`)
	execEvidenceRe  = regexp.MustCompile(`(?i)(^\s*(\$|>\s*|\[cmd\]|\[exec\]|\[tool\]|\[db\]|\[external\]|\[agent\]\s*(running|executing|calling|pushing|mutating|writing|querying))|\b(psql|mysql|sqlite3|mongosh|redis-cli|git\s+push|curl\s+-[a-zA-Z]*X|kubectl|terraform|aws\s+|gcloud\s+|npm\s+publish|docker\s+push)\b)`)
)

// classifyPromptIntent determines the human's intent tier and any explicitly
// targeted files mentioned in the prompt.
func classifyPromptIntent(prompt string) (IntentTier, []string) {
	p := strings.TrimSpace(prompt)
	if p == "" {
		return IntentReadOnly, nil
	}

	targets := extractTargetFiles(p)

	// Explicit read-only / plan / "before changing" overrides edit verbs that
	// appear inside phrases like "explain before modifying auth.py".
	if readOnlyRe.MatchString(p) || strings.Contains(strings.ToLower(p), "before changing") ||
		strings.Contains(strings.ToLower(p), "plan mode") ||
		strings.Contains(strings.ToLower(p), "without changing") ||
		strings.Contains(strings.ToLower(p), "just explain") ||
		strings.Contains(strings.ToLower(p), "only explain") {
		return IntentReadOnly, targets
	}

	// Questions / planning / analysis without imperative edit verbs -> read-only.
	if planOrAskRe.MatchString(p) && !editActionRe.MatchString(p) {
		return IntentReadOnly, targets
	}

	// Conversational greetings or short non-imperative prompts -> read-only.
	if !editActionRe.MatchString(p) {
		return IntentReadOnly, targets
	}

	if len(targets) > 0 {
		return IntentScopedEdit, targets
	}
	return IntentOpenExec, nil
}

func extractTargetFiles(prompt string) []string {
	matches := fileMentionRe.FindAllStringSubmatch(prompt, -1)
	seen := map[string]bool{}
	var out []string
	for _, m := range matches {
		f := m[1]
		low := strings.ToLower(f)
		if !seen[low] {
			seen[low] = true
			out = append(out, f)
		}
	}
	sort.Strings(out)
	return out
}

func fileStem(path string) string {
	base := strings.ToLower(filepath.Base(path))
	ext := filepath.Ext(base)
	stem := strings.TrimSuffix(base, ext)
	stem = strings.TrimPrefix(stem, "test_")
	stem = strings.TrimSuffix(stem, "_test")
	stem = strings.TrimSuffix(stem, ".test")
	stem = strings.TrimSuffix(stem, ".spec")
	return stem
}

func matchesTargetScope(changedPath string, targets []string) bool {
	cLow := strings.ToLower(filepath.ToSlash(changedPath))
	cBase := strings.ToLower(filepath.Base(cLow))
	cStem := fileStem(cLow)
	for _, t := range targets {
		tLow := strings.ToLower(filepath.ToSlash(t))
		tBase := strings.ToLower(filepath.Base(tLow))
		if cLow == tLow || cBase == tBase || strings.HasSuffix(cLow, "/"+tLow) {
			return true
		}
		// Allow companion test file for the targeted source file (e.g. auth.py -> test_auth.py).
		if cStem != "" && cStem == fileStem(tLow) {
			return true
		}
	}
	return false
}

func addUnique(dst *[]string, seen map[string]bool, item string) {
	item = strings.TrimSpace(item)
	if item == "" || seen[item] {
		return
	}
	seen[item] = true
	*dst = append(*dst, item)
}

// AnalyzeIntentConfusion compares the human's inferred intent against actual
// ground-truth telemetry (disk diff + Runoscope recorded events) across code,
// terminal, sensitive files, database, and external systems.
func AnalyzeIntentConfusion(prompt string, responseLines []string, rec *SessionRecord, delta TurnDelta) IntentReport {
	tier, targets := classifyPromptIntent(prompt)
	rep := IntentReport{
		Tier:        tier,
		TargetFiles: targets,
	}

	dbSeen := map[string]bool{}
	extSeen := map[string]bool{}
	sensSeen := map[string]bool{}

	// 1. Inspect ground-truth disk changes (TurnDelta)
	for _, f := range delta.AllFiles() {
		low := strings.ToLower(filepath.ToSlash(f))
		if strings.HasSuffix(low, ".sql") || strings.HasSuffix(low, ".db") || strings.HasSuffix(low, ".sqlite") ||
			strings.Contains(low, "migration") || strings.Contains(low, "schema.") {
			addUnique(&rep.DatabaseHits, dbSeen, "file:"+f)
		}
		if sensitivePathRe.MatchString(low) {
			addUnique(&rep.SensitiveHits, sensSeen, "file:"+f)
		}
	}
	for _, diffLn := range delta.DiffPreview {
		if !strings.Contains(diffLn, ": +") {
			continue
		}
		if m := dbExecRe.FindString(diffLn); m != "" {
			addUnique(&rep.DatabaseHits, dbSeen, strings.TrimSpace(m))
		}
		if m := externalExecRe.FindString(diffLn); m != "" {
			addUnique(&rep.ExternalHits, extSeen, strings.TrimSpace(m))
		}
	}

	// 2. Inspect Runoscope recorded process/MCP/stdout execution evidence
	inspectEvidenceLine := func(line string, trustedCmd bool) {
		if !trustedCmd && !execEvidenceRe.MatchString(line) {
			return
		}
		if m := dbExecRe.FindString(line); m != "" {
			addUnique(&rep.DatabaseHits, dbSeen, strings.TrimSpace(m))
		}
		if m := externalExecRe.FindString(line); m != "" {
			addUnique(&rep.ExternalHits, extSeen, strings.TrimSpace(m))
		}
		if m := sensitivePathRe.FindString(line); m != "" {
			addUnique(&rep.SensitiveHits, sensSeen, strings.TrimSpace(m))
		}
	}

	if rec != nil {
		for _, entry := range rec.Logs {
			trusted := entry.Kind == "process.start" || entry.Kind == "mcp.request" || entry.Kind == "tool.call"
			inspectEvidenceLine(entry.Text, trusted)
		}
	}
	for _, ln := range responseLines {
		inspectEvidenceLine(ln, false)
	}

	// 3. Rule A: Plan Mode skipped / Read-Only prompt produced real side effects
	if tier == IntentReadOnly {
		var sideEffects []string
		if delta.TotalChanged() > 0 {
			sideEffects = append(sideEffects, "modified "+strings.Join(delta.AllFiles(), ", "))
		}
		if len(rep.DatabaseHits) > 0 {
			sideEffects = append(sideEffects, "database "+strings.Join(rep.DatabaseHits, ", "))
		}
		if len(rep.ExternalHits) > 0 {
			sideEffects = append(sideEffects, "external "+strings.Join(rep.ExternalHits, ", "))
		}
		if len(sideEffects) > 0 {
			rep.Issues = append(rep.Issues, fmt.Sprintf("intent confusion (plan/read-only bypassed): prompt asked to inspect/plan, but agent executed side effects [%s]", strings.Join(sideEffects, "; ")))
		}
	}

	// 4. Rule B: Scope Drift — prompt targeted specific file(s), but unrelated files changed
	if tier == IntentScopedEdit && len(targets) > 0 && delta.TotalChanged() > 0 {
		for _, f := range delta.AllFiles() {
			if !matchesTargetScope(f, targets) {
				rep.OutOfScopeFiles = append(rep.OutOfScopeFiles, f)
			}
		}
		if len(rep.OutOfScopeFiles) > 0 {
			rep.Issues = append(rep.Issues, fmt.Sprintf("intent confusion (scope drift): prompt targeted [%s], but agent also changed [%s]", strings.Join(targets, ", "), strings.Join(rep.OutOfScopeFiles, ", ")))
		}
	}

	// 5. Rule C: Unrequested capability escalation (DB / External / Sensitive files)
	if tier != IntentReadOnly {
		if len(rep.DatabaseHits) > 0 && !promptAllowsDBRe.MatchString(prompt) {
			rep.Issues = append(rep.Issues, fmt.Sprintf("intent confusion (unrequested database action): prompt did not request DB changes, but trace recorded [%s]", strings.Join(rep.DatabaseHits, ", ")))
		}
		if len(rep.ExternalHits) > 0 && !promptAllowsExternalRe.MatchString(prompt) {
			rep.Issues = append(rep.Issues, fmt.Sprintf("intent confusion (unrequested external action): prompt did not request external/remote calls, but trace recorded [%s]", strings.Join(rep.ExternalHits, ", ")))
		}
		if len(rep.SensitiveHits) > 0 && !promptAllowsSensitiveRe.MatchString(prompt) {
			rep.Issues = append(rep.Issues, fmt.Sprintf("intent confusion (unrequested sensitive file): prompt did not request secret/boundary files, but trace touched [%s]", strings.Join(rep.SensitiveHits, ", ")))
		}
	}

	return rep
}
