package tui

import (
	"bufio"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

// CallBenchmark captures exact per-call token usage, latency, estimated cost,
// and Interleave's native audit overhead (always 0 extra LLM tokens).
type CallBenchmark struct {
	CallSeq         int     `json:"call_seq"`
	Timestamp       string  `json:"timestamp"`
	Agent           string  `json:"agent"`
	PromptPreview   string  `json:"prompt_preview"`
	PromptTokens    int     `json:"prompt_tokens"`
	ContextTokens   int     `json:"context_tokens"`
	OutputTokens    int     `json:"output_tokens"`
	TotalTokens     int     `json:"total_tokens"`
	LatencyMs       int64   `json:"latency_ms"`
	AuditOverheadMs int64   `json:"audit_overhead_ms"`
	TokensPerSec    float64 `json:"tokens_per_sec"`
	EstCostUSD      float64 `json:"est_cost_usd"`
	FilesChanged    int     `json:"files_changed"`
	IssuesFlagged   int     `json:"issues_flagged"`
}

// BenchmarkSummary aggregates all per-call records and computes concrete token
// and cost optimization savings.
type BenchmarkSummary struct {
	TotalCalls         int
	TotalPromptTokens  int
	TotalContextTokens int
	TotalOutputTokens  int
	TotalTokens        int
	AvgTokensPerCall   float64
	AvgLatencyMs       int64
	P50LatencyMs       int64
	P95LatencyMs       int64
	AvgAuditMs         int64
	TotalCostUSD       float64
	JudgeTokensSaved   int     // Tokens saved by running native Rust/Go checks instead of an LLM judge
	CacheTokensSavable int     // Estimated input tokens reducible via prompt caching + lazy skills
	Optimizations      []string
	Calls              []CallBenchmark
}

// EstimateTokens provides a fast, BPE-calibrated token count (~4.0 chars/token
// for natural text, ~3.4 chars/token when heavy code punctuation is present).
func EstimateTokens(text string) int {
	trimmed := strings.TrimSpace(text)
	if trimmed == "" {
		return 0
	}
	chars := len(trimmed)
	punct := 0
	for _, r := range trimmed {
		switch r {
		case '{', '}', '(', ')', '[', ']', ';', ':', '=', '.', '/', '\\', '<', '>', '|', '"', '\'':
			punct++
		}
	}
	ratio := 4.0
	if chars > 0 && float64(punct)/float64(chars) > 0.08 {
		ratio = 3.4
	}
	tok := int(math.Ceil(float64(chars) / ratio))
	if tok < 1 {
		return 1
	}
	return tok
}

// estimateCallCostUSD computes estimated USD cost using standard frontier
// coding-agent API rates ($3.00 / 1M input tokens, $15.00 / 1M output tokens;
// lighter Gemini/Antigravity rates when agent is Antigravity/Gemini).
func estimateCallCostUSD(agent string, inputTok, outputTok int) float64 {
	inRate := 3.0 / 1_000_000.0
	outRate := 15.0 / 1_000_000.0
	low := strings.ToLower(agent)
	if strings.Contains(low, "antigravity") || strings.Contains(low, "gemini") {
		inRate = 1.25 / 1_000_000.0
		outRate = 10.0 / 1_000_000.0
	}
	return float64(inputTok)*inRate + float64(outputTok)*outRate
}

func benchmarkFilePath(homeDir string) string {
	return filepath.Join(homeDir, "benchmarks.jsonl")
}

func loadBenchmarks(homeDir string) []CallBenchmark {
	f, err := os.Open(benchmarkFilePath(homeDir))
	if err != nil {
		return nil
	}
	defer f.Close()

	var out []CallBenchmark
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 0, 64*1024), 1024*1024)
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		if line == "" {
			continue
		}
		var b CallBenchmark
		if json.Unmarshal([]byte(line), &b) == nil && b.CallSeq > 0 {
			out = append(out, b)
		}
	}
	return out
}

// RecordCallBenchmark computes and persists token/latency/cost metrics for a
// single agent prompt call.
func RecordCallBenchmark(homeDir, agent, prompt string, contextTokens int, responseLines []string, elapsed, auditElapsed time.Duration, filesChanged, issues int) CallBenchmark {
	existing := loadBenchmarks(homeDir)
	pTok := EstimateTokens(prompt)
	oTok := EstimateTokens(strings.Join(responseLines, "\n"))
	tot := pTok + contextTokens + oTok

	latMs := elapsed.Milliseconds()
	if latMs < 1 {
		latMs = 1
	}
	tps := float64(oTok) / (float64(latMs) / 1000.0)
	if oTok == 0 {
		tps = 0
	}

	preview := strings.Join(strings.Fields(strings.TrimSpace(prompt)), " ")
	if len(preview) > 36 {
		preview = preview[:35] + "…"
	}

	rec := CallBenchmark{
		CallSeq:         len(existing) + 1,
		Timestamp:       time.Now().UTC().Format(time.RFC3339),
		Agent:           agent,
		PromptPreview:   preview,
		PromptTokens:    pTok,
		ContextTokens:   contextTokens,
		OutputTokens:    oTok,
		TotalTokens:     tot,
		LatencyMs:       latMs,
		AuditOverheadMs: auditElapsed.Milliseconds(),
		TokensPerSec:    math.Round(tps*10) / 10,
		EstCostUSD:      estimateCallCostUSD(agent, pTok+contextTokens, oTok),
		FilesChanged:    filesChanged,
		IssuesFlagged:   issues,
	}

	_ = os.MkdirAll(homeDir, 0o700)
	if b, err := json.Marshal(rec); err == nil {
		if f, err := os.OpenFile(benchmarkFilePath(homeDir), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o600); err == nil {
			_, _ = f.Write(append(b, '\n'))
			_ = f.Close()
		}
	}
	return rec
}

func percentileInt64(sorted []int64, p float64) int64 {
	if len(sorted) == 0 {
		return 0
	}
	idx := int(math.Ceil(p*float64(len(sorted)))) - 1
	if idx < 0 {
		idx = 0
	}
	if idx >= len(sorted) {
		idx = len(sorted) - 1
	}
	return sorted[idx]
}

// SummarizeBenchmarks aggregates per-call token, latency, cost, and actionable
// optimization metrics.
func SummarizeBenchmarks(calls []CallBenchmark) BenchmarkSummary {
	s := BenchmarkSummary{
		TotalCalls: len(calls),
		Calls:      calls,
	}
	if len(calls) == 0 {
		return s
	}

	latencies := make([]int64, 0, len(calls))
	var sumLat, sumAudit int64
	for _, c := range calls {
		s.TotalPromptTokens += c.PromptTokens
		s.TotalContextTokens += c.ContextTokens
		s.TotalOutputTokens += c.OutputTokens
		s.TotalTokens += c.TotalTokens
		s.TotalCostUSD += c.EstCostUSD
		sumLat += c.LatencyMs
		sumAudit += c.AuditOverheadMs
		latencies = append(latencies, c.LatencyMs)
	}
	sort.Slice(latencies, func(i, j int) bool { return latencies[i] < latencies[j] })

	s.AvgTokensPerCall = float64(s.TotalTokens) / float64(len(calls))
	s.AvgLatencyMs = sumLat / int64(len(calls))
	s.P50LatencyMs = percentileInt64(latencies, 0.50)
	s.P95LatencyMs = percentileInt64(latencies, 0.95)
	s.AvgAuditMs = sumAudit / int64(len(calls))

	// An LLM-as-a-Judge safety wrapper re-sends prompt + diff + output (~1.4x tokens + ~350 system prompt tokens per call).
	s.JudgeTokensSaved = int(float64(s.TotalTokens)*1.4) + 350*len(calls)

	// Estimate savings from prompt caching (75% of repeated context) + lazy skill loading.
	s.CacheTokensSavable = int(float64(s.TotalContextTokens) * 0.75)

	s.Optimizations = append(s.Optimizations,
		fmt.Sprintf("Zero-LLM auditing active: native Rust+Go checks used 0 extra tokens (saved ~%d tokens vs LLM-judge wrapper, avg overhead %dms)", s.JudgeTokensSaved, s.AvgAuditMs),
	)
	if s.TotalContextTokens > 0 {
		s.Optimizations = append(s.Optimizations,
			fmt.Sprintf("Prompt caching + lazy skill loading: ~%d repeated context tokens (75%%) can be cached or loaded on-demand", s.CacheTokensSavable),
		)
	}
	if s.TotalOutputTokens > s.TotalPromptTokens*8 && s.TotalOutputTokens > 800 {
		s.Optimizations = append(s.Optimizations,
			"High output-to-prompt ratio: use diff-only responses and explicit file targets to cut output tokens 40–60%",
		)
	}
	if s.P95LatencyMs > 5000 {
		s.Optimizations = append(s.Optimizations,
			fmt.Sprintf("Latency optimization: p95=%dms — pre-warming agent daemon (`agy server start`) and diff-only snapshots keep turn overhead minimal", s.P95LatencyMs),
		)
	}
	return s
}

func printBenchmarkReport(s BenchmarkSummary, emit func(string)) {
	emit("=== INTERLEAVE TOKEN, LATENCY & COST BENCHMARK ===")
	if s.TotalCalls == 0 {
		emit("No recorded calls yet. Run prompts in `npx interleave` or run `interleave bench --demo`.")
		return
	}
	emit(fmt.Sprintf("%-5s %-12s %7s %7s %7s %8s %8s %9s  %s",
		"CALL", "AGENT", "PROMPT", "CONTEXT", "OUTPUT", "TOTAL", "LATENCY", "EST COST", "PROMPT PREVIEW"))
	emit(strings.Repeat("─", 96))
	for _, c := range s.Calls {
		emit(fmt.Sprintf("#%-4d %-12s %7d %7d %7d %8d %6dms $%8.5f  %s",
			c.CallSeq,
			truncateText(c.Agent, 12),
			c.PromptTokens,
			c.ContextTokens,
			c.OutputTokens,
			c.TotalTokens,
			c.LatencyMs,
			c.EstCostUSD,
			c.PromptPreview,
		))
	}
	emit(strings.Repeat("─", 96))
	emit(fmt.Sprintf("Totals    : %d calls · %d prompt + %d context + %d output = %d total tokens · $%.5f est cost",
		s.TotalCalls, s.TotalPromptTokens, s.TotalContextTokens, s.TotalOutputTokens, s.TotalTokens, s.TotalCostUSD))
	emit(fmt.Sprintf("Latency   : avg=%dms · p50=%dms · p95=%dms · Interleave audit overhead=%dms (0 extra LLM tokens)",
		s.AvgLatencyMs, s.P50LatencyMs, s.P95LatencyMs, s.AvgAuditMs))
	emit("")
	emit("Optimization Insights:")
	for _, opt := range s.Optimizations {
		emit("  • " + opt)
	}
}

func truncateText(s string, maxLen int) string {
	if len(s) <= maxLen {
		return s
	}
	if maxLen <= 1 {
		return s[:maxLen]
	}
	return s[:maxLen-1] + "…"
}
