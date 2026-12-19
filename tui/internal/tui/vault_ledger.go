package tui

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// LedgerEntry is one append-only, hash-chained record in the cross-session
// audit ledger. Because every session increments Seq and chains PrevLedgerHash
// -> LedgerHash, deleting a trace file, truncating the ledger, or corrupting
// even 1 byte of a stored trace is immediately detectable.
type LedgerEntry struct {
	Seq            int    `json:"seq"`
	Timestamp      string `json:"timestamp"`
	SessionID      string `json:"session_id"`
	TraceFile      string `json:"trace_file"`
	TraceSHA256    string `json:"trace_sha256"`
	ReceiptFile    string `json:"receipt_file,omitempty"`
	ReceiptSHA256  string `json:"receipt_sha256,omitempty"`
	FinalEventHash string `json:"final_event_hash"`
	PrevLedgerHash string `json:"prev_ledger_hash"`
	LedgerHash     string `json:"ledger_hash"`
}

// IntegrityReport summarizes a full storage integrity & recovery check across
// the primary audit directory (.interleave/) and the independent shadow vault.
type IntegrityReport struct {
	PrimaryLedgerOK bool
	VaultLedgerOK   bool
	TotalSessions   int
	VerifiedCount   int
	Corrupted       []string
	Deleted         []string
	LedgerIssues    []string
	Recovered       []string
	VaultDir        string
}

func (r IntegrityReport) Healthy() bool {
	return r.PrimaryLedgerOK && len(r.Corrupted) == 0 && len(r.Deleted) == 0 && len(r.LedgerIssues) == 0
}

// vaultDirForHome returns an independent storage directory outside the active
// workspace so wiping `.interleave/` in the repo cannot erase the mirrored
// ledger or sealed trace copies.
func vaultDirForHome(homeDir string) string {
	if custom := strings.TrimSpace(os.Getenv("INTERLEAVE_VAULT_DIR")); custom != "" {
		return custom
	}
	abs, err := filepath.Abs(homeDir)
	if err != nil {
		abs = homeDir
	}
	h := sha256.Sum256([]byte(abs))
	tag := hex.EncodeToString(h[:6])

	if userHome, err := os.UserHomeDir(); err == nil && userHome != "" {
		candidate := filepath.Join(userHome, ".interleave-vault", tag)
		if os.MkdirAll(candidate, 0o700) == nil {
			return candidate
		}
	}
	return filepath.Join(os.TempDir(), "interleave-vault", tag)
}

func sha256File(path string) (string, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:]), nil
}

func computeLedgerHash(e LedgerEntry) string {
	payload := fmt.Sprintf("%d|%s|%s|%s|%s|%s|%s|%s|%s",
		e.Seq, e.Timestamp, e.SessionID, e.TraceFile, e.TraceSHA256,
		e.ReceiptFile, e.ReceiptSHA256, e.FinalEventHash, e.PrevLedgerHash)
	sum := sha256.Sum256([]byte(payload))
	return hex.EncodeToString(sum[:])
}

func readLedger(path string) ([]LedgerEntry, []string) {
	f, err := os.Open(path)
	if err != nil {
		return nil, nil
	}
	defer f.Close()

	var entries []LedgerEntry
	var issues []string
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 0, 64*1024), 1024*1024)

	expectedSeq := 1
	expectedPrev := "ledger-genesis"
	lineNum := 0
	for sc.Scan() {
		lineNum++
		raw := strings.TrimSpace(sc.Text())
		if raw == "" {
			continue
		}
		var e LedgerEntry
		if err := json.Unmarshal([]byte(raw), &e); err != nil {
			issues = append(issues, fmt.Sprintf("ledger line %d corrupted JSON", lineNum))
			continue
		}
		if e.Seq != expectedSeq {
			issues = append(issues, fmt.Sprintf("ledger sequence gap at line %d: got seq #%d, expected #%d (entry deleted or reordered)", lineNum, e.Seq, expectedSeq))
		}
		if e.PrevLedgerHash != expectedPrev {
			issues = append(issues, fmt.Sprintf("ledger hash chain broken at seq #%d", e.Seq))
		}
		wantHash := computeLedgerHash(e)
		if e.LedgerHash != wantHash {
			issues = append(issues, fmt.Sprintf("ledger entry #%d modified (hash mismatch)", e.Seq))
		}
		expectedSeq = e.Seq + 1
		expectedPrev = e.LedgerHash
		entries = append(entries, e)
	}
	return entries, issues
}

func appendLedgerLine(path string, e LedgerEntry) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	b, err := json.Marshal(e)
	if err != nil {
		return err
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o600)
	if err != nil {
		return err
	}
	defer f.Close()
	_, err = f.Write(append(b, '\n'))
	return err
}

func copySealedReadOnly(src, dst string) error {
	if err := os.MkdirAll(filepath.Dir(dst), 0o700); err != nil {
		return err
	}
	b, err := os.ReadFile(src)
	if err != nil {
		return err
	}
	// If an older file somehow exists, make writable briefly before replacing.
	_ = os.Chmod(dst, 0o600)
	if err := os.WriteFile(dst, b, 0o444); err != nil {
		return err
	}
	return os.Chmod(dst, 0o444)
}

// SealSessionToLedger appends a hash-chained ledger record for a finalized
// session, replicates the trace & receipt into the out-of-workspace shadow
// vault sealed read-only (0444), and optionally ships the checkpoint to an
// enterprise remote WORM/mirror URL (INTERLEAVE_MIRROR_URL).
func SealSessionToLedger(homeDir, vaultDir string, rec *SessionRecord) (LedgerEntry, error) {
	if rec == nil || rec.TracePath == "" {
		return LedgerEntry{}, fmt.Errorf("missing trace path")
	}
	if vaultDir == "" {
		vaultDir = vaultDirForHome(homeDir)
	}

	traceHash, err := sha256File(rec.TracePath)
	if err != nil {
		return LedgerEntry{}, err
	}
	rcptFile := ""
	rcptHash := ""
	if rec.ReceiptPath != "" {
		if h, err := sha256File(rec.ReceiptPath); err == nil {
			rcptFile = filepath.Base(rec.ReceiptPath)
			rcptHash = h
		}
	}

	vaultLedger := filepath.Join(vaultDir, "ledger.jsonl")
	primaryLedger := filepath.Join(homeDir, "ledger.jsonl")

	// Authoritative sequence comes from the vault ledger first (survives local wipes).
	existing, _ := readLedger(vaultLedger)
	if len(existing) == 0 {
		existing, _ = readLedger(primaryLedger)
	}

	nextSeq := 1
	prevHash := "ledger-genesis"
	if len(existing) > 0 {
		last := existing[len(existing)-1]
		nextSeq = last.Seq + 1
		prevHash = last.LedgerHash
	}

	entry := LedgerEntry{
		Seq:            nextSeq,
		Timestamp:      time.Now().UTC().Format(time.RFC3339Nano),
		SessionID:      rec.ID,
		TraceFile:      filepath.Base(rec.TracePath),
		TraceSHA256:    traceHash,
		ReceiptFile:    rcptFile,
		ReceiptSHA256:  rcptHash,
		FinalEventHash: rec.FinalHash,
		PrevLedgerHash: prevHash,
	}
	entry.LedgerHash = computeLedgerHash(entry)

	_ = appendLedgerLine(primaryLedger, entry)
	if err := appendLedgerLine(vaultLedger, entry); err != nil {
		return entry, err
	}

	// Mirror trace + receipt into independent vault sealed read-only (0444).
	vaultRuns := filepath.Join(vaultDir, "runs")
	_ = copySealedReadOnly(rec.TracePath, filepath.Join(vaultRuns, entry.TraceFile))
	if rcptFile != "" {
		_ = copySealedReadOnly(rec.ReceiptPath, filepath.Join(vaultRuns, rcptFile))
	}

	// Optional enterprise remote WORM / S3 Object Lock ingest hook.
	if mirrorURL := strings.TrimSpace(os.Getenv("INTERLEAVE_MIRROR_URL")); mirrorURL != "" {
		go shipLedgerCheckpoint(mirrorURL, entry)
	}

	return entry, nil
}

func shipLedgerCheckpoint(url string, entry LedgerEntry) {
	b, err := json.Marshal(entry)
	if err != nil {
		return
	}
	client := &http.Client{Timeout: 3 * time.Second}
	req, err := http.NewRequest(http.MethodPost, url, bytes.NewReader(b))
	if err != nil {
		return
	}
	req.Header.Set("Content-Type", "application/json")
	if tok := strings.TrimSpace(os.Getenv("INTERLEAVE_MIRROR_TOKEN")); tok != "" {
		req.Header.Set("Authorization", "Bearer "+tok)
	}
	resp, err := client.Do(req)
	if err == nil && resp != nil {
		_ = resp.Body.Close()
	}
}

// AuditAndRecoverStore checks the primary audit store against the hash-chained
// ledger and independent shadow vault. It detects:
//   - 1-byte data corruption in any stored trace
//   - Deleted individual trace files
//   - Complete deletion/wipe of `.interleave/` or truncation of `ledger.jsonl`
//   - Broken ledger hash chain or missing sequence numbers
//
// When autoRecover is true, corrupted or deleted traces are restored from the
// verified read-only vault mirror (only if the vault copy matches the signed
// SHA-256 digest in the ledger).
func AuditAndRecoverStore(homeDir, vaultDir string, autoRecover bool) IntegrityReport {
	if vaultDir == "" {
		vaultDir = vaultDirForHome(homeDir)
	}
	rep := IntegrityReport{
		PrimaryLedgerOK: true,
		VaultLedgerOK:   true,
		VaultDir:        vaultDir,
	}

	primaryLedger := filepath.Join(homeDir, "ledger.jsonl")
	vaultLedger := filepath.Join(vaultDir, "ledger.jsonl")

	primaryEntries, primaryIssues := readLedger(primaryLedger)
	vaultEntries, vaultIssues := readLedger(vaultLedger)

	if len(vaultIssues) > 0 {
		rep.VaultLedgerOK = false
		rep.LedgerIssues = append(rep.LedgerIssues, vaultIssues...)
	}
	if len(primaryIssues) > 0 {
		rep.PrimaryLedgerOK = false
		rep.LedgerIssues = append(rep.LedgerIssues, primaryIssues...)
	}

	// Detect complete wipe or truncation of primary ledger against the independent vault!
	authEntries := primaryEntries
	if len(vaultEntries) > len(primaryEntries) {
		rep.PrimaryLedgerOK = false
		rep.LedgerIssues = append(rep.LedgerIssues, fmt.Sprintf("local ledger wiped/truncated: primary has %d session(s), independent vault has %d", len(primaryEntries), len(vaultEntries)))
		authEntries = vaultEntries
		if autoRecover {
			if vb, err := os.ReadFile(vaultLedger); err == nil {
				_ = os.MkdirAll(homeDir, 0o700)
				if os.WriteFile(primaryLedger, vb, 0o600) == nil {
					rep.Recovered = append(rep.Recovered, "ledger.jsonl (restored from shadow vault)")
				}
			}
		}
	} else if len(vaultEntries) > 0 && len(primaryEntries) == len(vaultEntries) {
		if primaryEntries[len(primaryEntries)-1].LedgerHash != vaultEntries[len(vaultEntries)-1].LedgerHash {
			rep.PrimaryLedgerOK = false
			rep.LedgerIssues = append(rep.LedgerIssues, "primary ledger head hash disagrees with independent shadow vault")
			authEntries = vaultEntries
		}
	}

	rep.TotalSessions = len(authEntries)
	primaryRuns := filepath.Join(homeDir, "runs")
	vaultRuns := filepath.Join(vaultDir, "runs")

	for _, e := range authEntries {
		pTrace := filepath.Join(primaryRuns, e.TraceFile)
		vTrace := filepath.Join(vaultRuns, e.TraceFile)

		gotHash, err := sha256File(pTrace)
		if err != nil {
			// Primary trace file was DELETED!
			rep.Deleted = append(rep.Deleted, fmt.Sprintf("seq #%d %s (missing on disk)", e.Seq, e.TraceFile))
			if autoRecover {
				if vHash, vErr := sha256File(vTrace); vErr == nil && vHash == e.TraceSHA256 {
					_ = os.MkdirAll(primaryRuns, 0o700)
					if b, rErr := os.ReadFile(vTrace); rErr == nil && os.WriteFile(pTrace, b, 0o600) == nil {
						rep.Recovered = append(rep.Recovered, fmt.Sprintf("seq #%d %s (recovered after deletion)", e.Seq, e.TraceFile))
						if e.ReceiptFile != "" {
							if rb, rrErr := os.ReadFile(filepath.Join(vaultRuns, e.ReceiptFile)); rrErr == nil {
								_ = os.WriteFile(filepath.Join(primaryRuns, e.ReceiptFile), rb, 0o600)
							}
						}
					}
				}
			}
			continue
		}

		if gotHash != e.TraceSHA256 {
			// Primary trace file was CORRUPTED / MODIFIED!
			rep.Corrupted = append(rep.Corrupted, fmt.Sprintf("seq #%d %s (expected %s…, got %s…)", e.Seq, e.TraceFile, e.TraceSHA256[:12], gotHash[:12]))
			if autoRecover {
				if vHash, vErr := sha256File(vTrace); vErr == nil && vHash == e.TraceSHA256 {
					if b, rErr := os.ReadFile(vTrace); rErr == nil && os.WriteFile(pTrace, b, 0o600) == nil {
						rep.Recovered = append(rep.Recovered, fmt.Sprintf("seq #%d %s (restored clean copy from vault)", e.Seq, e.TraceFile))
					}
				}
			}
			continue
		}

		rep.VerifiedCount++
	}

	return rep
}
