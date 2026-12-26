package lsmcore

import (
	"encoding/gob"
	"encoding/json"
	"errors"
	"fmt"
	"math/bits"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync/atomic"
	"time"
)

const (
	maxHeight               = 32
	defaultMaxActiveNodes   = 1024
	defaultSortedListSize   = 1024
	defaultSortedListLevels = 3
	defaultCheckInterval    = 10 * time.Millisecond
	manifestName            = "MANIFEST"
	manifestTempName        = "MANIFEST.tmp"
)

var errClosed = errors.New("lsmcore: db is closed")

// OpType identifies a put or delete operation.
type OpType uint8

const (
	// OpPut stores a value.
	OpPut OpType = iota
	// OpDelete records a tombstone with a nil value.
	OpDelete
)

// KV is one entry in a Write batch.
type KV struct {
	Key   string
	Type  OpType
	Value interface{}
}

// Op is one versioned record returned by Scan.
type Op struct {
	Version uint64
	Type    OpType
	Value   interface{}
}

// ScanOption configures Scan.
type ScanOption func(*scanOptions)

// WithEnd limits Scan to keys strictly less than end.
func WithEnd(end string) ScanOption {
	return func(o *scanOptions) {
		o.end = end
		o.hasEnd = true
	}
}

// WithVersionBegin limits Scan to versions at least begin.
func WithVersionBegin(begin uint64) ScanOption {
	return func(o *scanOptions) {
		o.versionBegin = begin
	}
}

// WithVersionEnd limits Scan to versions at most end; a negative end means unbounded.
func WithVersionEnd(end int64) ScanOption {
	return func(o *scanOptions) {
		if end < 0 {
			o.hasVersionEnd = false
			return
		}
		o.versionEnd = uint64(end)
		o.hasVersionEnd = true
	}
}

// DB is an LSM store safe for concurrent use.
type DB interface {
	// Write stores kvs at one shared version; empty batches do not advance the version.
	Write(kvs []KV) error
	// Scan returns entries with key >= start, each key's ops ordered by descending
	// version. Versions older than a key's newest tombstone may be absent after compaction.
	Scan(start string, opts ...ScanOption) map[string][]Op
	// Close stops background work, fails later writes, and is safe to call repeatedly.
	Close() error
}

// Config configures NewDB; non-positive numeric fields use defaults.
// A non-empty Dir enables file mode, which stores sorted lists on disk and
// accepts nil, built-in scalar (bool, numeric, string), and []byte values.
type Config struct {
	MaxActiveNodes   int
	SortedListSize   int
	SortedListLevels int
	CheckInterval    time.Duration
	Dir              string
}

type scanOptions struct {
	end           string
	hasEnd        bool
	versionBegin  uint64
	versionEnd    uint64
	hasVersionEnd bool
}

type record struct {
	Key string
	Op
}

type node struct {
	record
	next [maxHeight]atomic.Pointer[node]
}

type skipList struct {
	head *node
	size atomic.Int64
}

func newSkipList() *skipList {
	return &skipList{head: &node{}}
}

func normalizeBatch(kvs []KV) []KV {
	if len(kvs) == 0 {
		return nil
	}
	last := make(map[string]int, len(kvs))
	for i, kv := range kvs {
		last[kv.Key] = i
	}
	out := make([]KV, 0, len(last))
	for i, kv := range kvs {
		if last[kv.Key] != i {
			continue
		}
		if kv.Type == OpDelete {
			kv.Value = nil
		}
		out = append(out, kv)
	}
	return out
}

func (s *skipList) Write(version uint64, kvs []KV) {
	s.writeNormalizedBatch(version, normalizeBatch(kvs))
}

func (s *skipList) writeNormalizedBatch(version uint64, kvs []KV) {
	for _, kv := range kvs {
		n := &node{record: record{
			Key: kv.Key,
			Op: Op{
				Version: version,
				Type:    kv.Type,
				Value:   kv.Value,
			},
		}}
		height := heightFor(version, kv.Key)
		for lvl := 0; lvl < height; {
			pred, succ := s.find(n, lvl)
			n.next[lvl].Store(succ)
			if pred.next[lvl].CompareAndSwap(succ, n) {
				lvl++
			}
		}
		s.size.Add(1)
	}
}

func (s *skipList) scanInto(res map[string][]Op, start string, o scanOptions) {
	pred := s.head
	var cur *node
	for lvl := maxHeight - 1; lvl >= 0; lvl-- {
		cur = pred.next[lvl].Load()
		for cur != nil && cur.Key < start {
			pred = cur
			cur = pred.next[lvl].Load()
		}
	}
	for n := cur; n != nil; n = n.next[0].Load() {
		if o.hasEnd && n.Key >= o.end {
			break
		}
		if n.Version >= o.versionBegin && (!o.hasVersionEnd || n.Version <= o.versionEnd) {
			res[n.Key] = append(res[n.Key], n.Op)
		}
	}
}

func (s *skipList) find(n *node, level int) (*node, *node) {
	pred := s.head
	var succ *node
	for lvl := maxHeight - 1; lvl >= level; lvl-- {
		succ = pred.next[lvl].Load()
		for succ != nil && (succ.Key < n.Key || (succ.Key == n.Key && succ.Version > n.Version)) {
			pred = succ
			succ = pred.next[lvl].Load()
		}
	}
	return pred, succ
}

// The deterministic hash avoids shared random state in the lock-free write
// path; the key varies heights within one batch, and the version varies heights
// for the same key across batches.
func heightFor(version uint64, key string) int {
	const (
		fnvOffset = 14695981039346656037
		fnvPrime  = 1099511628211
	)
	h := uint64(fnvOffset)
	h ^= version
	h *= fnvPrime
	for i := 0; i < len(key); i++ {
		h ^= uint64(key[i])
		h *= fnvPrime
	}
	h ^= h >> 30
	h *= 0xbf58476d1ce4e5b9
	h ^= h >> 27
	h *= 0x94d049bb133111eb
	h ^= h >> 31
	return min(bits.TrailingZeros64(h)+1, maxHeight)
}

type sortedList interface {
	scanInto(res map[string][]Op, start string, o scanOptions)
	records() []record
	minKey() string
	maxKey() string
}

type memSortedList struct {
	data []record
}

func (l *memSortedList) records() []record {
	return l.data
}

func (l *memSortedList) minKey() string {
	return l.data[0].Key
}

func (l *memSortedList) maxKey() string {
	return l.data[len(l.data)-1].Key
}

func (l *memSortedList) scanInto(res map[string][]Op, start string, o scanOptions) {
	first := sort.Search(len(l.data), func(i int) bool {
		return l.data[i].Key >= start
	})
	for _, r := range l.data[first:] {
		if o.hasEnd && r.Key >= o.end {
			break
		}
		if r.Version >= o.versionBegin && (!o.hasVersionEnd || r.Version <= o.versionEnd) {
			res[r.Key] = append(res[r.Key], r.Op)
		}
	}
}

type fileSortedList struct {
	memSortedList
	path string
}

type level struct {
	lists []sortedList
}

func (l level) scanInto(res map[string][]Op, start string, o scanOptions) {
	first := sort.Search(len(l.lists), func(i int) bool {
		return l.lists[i].maxKey() >= start
	})
	for _, list := range l.lists[first:] {
		if o.hasEnd && list.minKey() >= o.end {
			break
		}
		list.scanInto(res, start, o)
	}
}

type dbState struct {
	active   *skipList
	readOnly []*skipList
	levels   []level
}

type db struct {
	dbVersion atomic.Uint64
	state     atomic.Pointer[dbState]
	// writers tracks in-flight DB.Write calls; compaction waits for zero so
	// every read-only skiplist is quiescent before snapshotting.
	writers        atomic.Int64
	maxActiveNodes int64
	sortedListSize int
	checkInterval  time.Duration
	dir            string
	nextFileID     uint64
	initErr        error
	stop           chan struct{}
	done           chan struct{}
	closed         atomic.Bool
}

// NewDB opens a DB with cfg defaults applied and starts background maintenance.
func NewDB(cfg Config) DB {
	if cfg.MaxActiveNodes <= 0 {
		cfg.MaxActiveNodes = defaultMaxActiveNodes
	}
	if cfg.SortedListSize <= 0 {
		cfg.SortedListSize = defaultSortedListSize
	}
	if cfg.SortedListLevels <= 0 {
		cfg.SortedListLevels = defaultSortedListLevels
	}
	if cfg.CheckInterval <= 0 {
		cfg.CheckInterval = defaultCheckInterval
	}
	d := &db{
		maxActiveNodes: int64(cfg.MaxActiveNodes),
		sortedListSize: cfg.SortedListSize,
		checkInterval:  cfg.CheckInterval,
		dir:            cfg.Dir,
		nextFileID:     1,
		stop:           make(chan struct{}),
		done:           make(chan struct{}),
	}
	levels := make([]level, cfg.SortedListLevels)
	var version uint64
	if d.dir != "" {
		if err := os.MkdirAll(d.dir, 0o755); err != nil {
			d.initErr = err
		} else if loaded, v, err := d.load(cfg.SortedListLevels); err != nil {
			d.initErr = err
		} else {
			levels = loaded
			version = v
		}
	}
	d.dbVersion.Store(version)
	d.state.Store(&dbState{
		active: newSkipList(),
		levels: levels,
	})
	go d.background()
	return d
}

func (d *db) Write(kvs []KV) error {
	if d.initErr != nil {
		return d.initErr
	}
	if d.closed.Load() {
		return errClosed
	}
	if len(kvs) == 0 {
		return nil
	}
	kvs = normalizeBatch(kvs)
	if d.dir != "" {
		for _, kv := range kvs {
			if kv.Value == nil {
				continue
			}
			switch kv.Value.(type) {
			case bool, int, int8, int16, int32, int64,
				uint, uint8, uint16, uint32, uint64, uintptr,
				float32, float64, complex64, complex128,
				string, []byte:
			default:
				return fmt.Errorf("lsmcore: unsupported file value type %T", kv.Value)
			}
		}
	}
	// Track the in-flight write before loading state; if rotation makes this
	// write's skiplist read-only meanwhile, compaction waits for the write
	// before snapshotting it.
	d.writers.Add(1)
	defer d.writers.Add(-1)
	version := d.dbVersion.Add(1)
	d.state.Load().active.writeNormalizedBatch(version, kvs)
	return nil
}

func (d *db) Scan(start string, opts ...ScanOption) map[string][]Op {
	var o scanOptions
	for _, opt := range opts {
		opt(&o)
	}
	st := d.state.Load()
	res := make(map[string][]Op)
	st.active.scanInto(res, start, o)
	for _, skipList := range st.readOnly {
		skipList.scanInto(res, start, o)
	}
	for _, lvl := range st.levels {
		lvl.scanInto(res, start, o)
	}
	for _, ops := range res {
		sort.Slice(ops, func(i, j int) bool {
			return ops[i].Version > ops[j].Version
		})
	}
	return res
}

func (d *db) Close() error {
	if d.closed.CompareAndSwap(false, true) {
		close(d.stop)
	}
	<-d.done
	return nil
}

func (d *db) background() {
	ticker := time.NewTicker(d.checkInterval)
	defer close(d.done)
	defer ticker.Stop()
	for {
		select {
		case <-d.stop:
			return
		case <-ticker.C:
			st := d.state.Load()
			if st.active.size.Load() >= d.maxActiveNodes {
				readOnly := make([]*skipList, len(st.readOnly), len(st.readOnly)+1)
				copy(readOnly, st.readOnly)
				readOnly = append(readOnly, st.active)
				d.state.Store(&dbState{
					active:   newSkipList(),
					readOnly: readOnly,
					levels:   st.levels,
				})
			}
			d.compact()
		}
	}
}

func (d *db) compact() {
	if d.initErr != nil {
		return
	}
	st := d.state.Load()
	// Compact once two read-only skiplists are available and no write is in flight.
	if len(st.readOnly) <= 1 || d.writers.Load() != 0 {
		return
	}
	var incoming []record
	for _, skipList := range st.readOnly {
		for n := skipList.head.next[0].Load(); n != nil; n = n.next[0].Load() {
			incoming = append(incoming, n.record)
		}
	}
	levels := append([]level(nil), st.levels...)
	if len(incoming) > 0 {
		records := compactRecords(incoming)
		levels[0] = level{lists: d.mergeLists(levels[0].lists, &memSortedList{data: records})}
	}
	for i := 0; i+1 < len(levels); i++ {
		budget := d.sortedListSize << i
		for {
			total := 0
			for _, list := range levels[i].lists {
				total += len(list.records())
			}
			if total <= budget || len(levels[i].lists) == 0 {
				break
			}
			picked := pickLeastOverlappingList(levels[i], levels[i+1])
			selected := levels[i].lists[picked]
			remaining := make([]sortedList, 0, len(levels[i].lists)-1)
			remaining = append(remaining, levels[i].lists[:picked]...)
			remaining = append(remaining, levels[i].lists[picked+1:]...)
			levels[i] = level{lists: remaining}
			levels[i+1] = level{lists: d.mergeLists(levels[i+1].lists, selected)}
		}
	}
	updated, err := d.persist(levels)
	if err != nil {
		// Keep the previous snapshot and state; a later compaction retries.
		return
	}
	if d.dir != "" {
		keep := make(map[string]bool)
		for _, lvl := range updated {
			for _, list := range lvl.lists {
				if file, ok := list.(*fileSortedList); ok {
					keep[file.path] = true
				}
			}
		}
		// Removal is best-effort after the manifest commit; leftovers are
		// unreferenced files that the next open reclaims.
		for _, lvl := range st.levels {
			for _, list := range lvl.lists {
				if file, ok := list.(*fileSortedList); ok && !keep[file.path] {
					_ = os.Remove(file.path)
				}
			}
		}
	}
	d.state.Store(&dbState{
		active: st.active,
		levels: updated,
	})
}

func (d *db) mergeLists(next []sortedList, incoming sortedList) []sortedList {
	smallest := incoming.minKey()
	largest := incoming.maxKey()
	lo := sort.Search(len(next), func(i int) bool {
		return next[i].maxKey() >= smallest
	})
	hi := lo
	for hi < len(next) && next[hi].minKey() <= largest {
		hi++
	}
	combined := make([]sortedList, 0, 1+hi-lo)
	combined = append(combined, incoming)
	combined = append(combined, next[lo:hi]...)
	outputs := d.compactLists(combined)
	result := make([]sortedList, 0, len(next)-(hi-lo)+len(outputs))
	result = append(result, next[:lo]...)
	result = append(result, outputs...)
	result = append(result, next[hi:]...)
	return result
}

func (d *db) compactLists(lists []sortedList) []sortedList {
	var records []record
	for _, list := range lists {
		records = append(records, list.records()...)
	}
	records = compactRecords(records)
	result := make([]sortedList, 0, (len(records)+d.sortedListSize-1)/d.sortedListSize)
	for len(records) > 0 {
		// Never split versions of one key across sorted lists, even when they
		// exceed sortedListSize on their own.
		end := 0
		for end < len(records) {
			key := records[end].Key
			keyEnd := end + 1
			for keyEnd < len(records) && records[keyEnd].Key == key {
				keyEnd++
			}
			if end > 0 && keyEnd > d.sortedListSize {
				break
			}
			end = keyEnd
		}
		result = append(result, &memSortedList{data: append([]record(nil), records[:end]...)})
		records = records[end:]
	}
	return result
}

// pickLeastOverlappingList picks the current-level list with the smallest
// ratio of overlapping next-level records to its own record count.
func pickLeastOverlappingList(current level, next level) int {
	best := 0
	bestOverlap, bestOwn := 0, 1
	for i, list := range current.lists {
		smallest := list.minKey()
		largest := list.maxKey()
		overlap := 0
		for _, nextList := range next.lists {
			nextRecords := nextList.records()
			lo := sort.Search(len(nextRecords), func(j int) bool {
				return nextRecords[j].Key >= smallest
			})
			hi := sort.Search(len(nextRecords), func(j int) bool {
				return nextRecords[j].Key > largest
			})
			overlap += hi - lo
		}
		own := len(list.records())
		if i == 0 || overlap*bestOwn < bestOverlap*own {
			best = i
			bestOverlap = overlap
			bestOwn = own
		}
	}
	return best
}

// compactRecords drops versions older than each key's newest tombstone.
func compactRecords(records []record) []record {
	sort.Slice(records, func(i, j int) bool {
		if records[i].Key != records[j].Key {
			return records[i].Key < records[j].Key
		}
		return records[i].Version > records[j].Version
	})
	kept := records[:0]
	for i := 0; i < len(records); {
		key := records[i].Key
		deleted := false
		for ; i < len(records) && records[i].Key == key; i++ {
			if deleted {
				continue
			}
			r := records[i]
			kept = append(kept, r)
			if r.Type == OpDelete {
				deleted = true
			}
		}
	}
	return kept
}

type diskManifest struct {
	Levels [][]string `json:"levels"`
}

func (d *db) persist(levels []level) ([]level, error) {
	if d.dir == "" {
		return levels, nil
	}
	updated := append([]level(nil), levels...)
	var created []*fileSortedList
	cleanup := func() {
		// Best-effort cleanup; leftovers are unreferenced and reclaimed on open.
		for _, list := range created {
			_ = os.Remove(list.path)
		}
	}
	manifest := diskManifest{Levels: make([][]string, len(updated))}
	for i, lvl := range updated {
		lists := make([]sortedList, len(lvl.lists))
		copy(lists, lvl.lists)
		for j, list := range lists {
			file, ok := list.(*fileSortedList)
			if !ok {
				var err error
				file, err = d.writeList(list.records())
				if err != nil {
					cleanup()
					return levels, err
				}
				created = append(created, file)
				lists[j] = file
			}
			manifest.Levels[i] = append(manifest.Levels[i], filepath.Base(file.path))
		}
		updated[i] = level{lists: lists}
	}
	if err := writeManifest(d.dir, manifest); err != nil {
		cleanup()
		return levels, err
	}
	return updated, nil
}

func (d *db) writeList(records []record) (*fileSortedList, error) {
	id := d.nextFileID
	d.nextFileID++
	path := filepath.Join(d.dir, fmt.Sprintf("list-%06d.dat", id))
	if err := writeListFile(path, records); err != nil {
		return nil, err
	}
	return &fileSortedList{
		memSortedList: memSortedList{data: records},
		path:          path,
	}, nil
}

func (d *db) load(levelCount int) ([]level, uint64, error) {
	entries, err := os.ReadDir(d.dir)
	if err != nil {
		return nil, 0, err
	}
	listIDs := make(map[string]bool)
	var maxID uint64
	for _, entry := range entries {
		name := entry.Name()
		if name == manifestTempName {
			// Stale temp manifests are discarded; recovery uses MANIFEST.
			_ = os.Remove(filepath.Join(d.dir, name))
			continue
		}
		if strings.HasPrefix(name, "list-") && strings.HasSuffix(name, ".dat") {
			id, err := strconv.ParseUint(strings.TrimSuffix(strings.TrimPrefix(name, "list-"), ".dat"), 10, 64)
			if err != nil {
				return nil, 0, fmt.Errorf("lsmcore: invalid list file %q: %w", name, err)
			}
			listIDs[name] = true
			if id > maxID {
				maxID = id
			}
		}
	}
	d.nextFileID = maxID + 1
	data, err := os.ReadFile(filepath.Join(d.dir, manifestName))
	if errors.Is(err, os.ErrNotExist) {
		// Best-effort cleanup; without a manifest no list file is referenced.
		for name := range listIDs {
			_ = os.Remove(filepath.Join(d.dir, name))
		}
		return make([]level, levelCount), 0, nil
	}
	if err != nil {
		return nil, 0, err
	}
	var manifest diskManifest
	if err := json.Unmarshal(data, &manifest); err != nil {
		return nil, 0, err
	}
	if len(manifest.Levels) > levelCount {
		levelCount = len(manifest.Levels)
	}
	levels := make([]level, levelCount)
	referenced := make(map[string]bool)
	var version uint64
	for i, names := range manifest.Levels {
		lists := make([]sortedList, 0, len(names))
		for _, name := range names {
			path := filepath.Join(d.dir, name)
			records, err := readListFile(path)
			if err != nil {
				return nil, 0, err
			}
			for _, r := range records {
				if r.Version > version {
					version = r.Version
				}
			}
			referenced[name] = true
			lists = append(lists, &fileSortedList{
				memSortedList: memSortedList{data: records},
				path:          path,
			})
		}
		levels[i] = level{lists: lists}
	}
	for name := range listIDs {
		if !referenced[name] {
			// Best-effort cleanup; leftovers are reclaimed on the next open.
			_ = os.Remove(filepath.Join(d.dir, name))
		}
	}
	return levels, version, nil
}

func writeListFile(path string, records []record) error {
	// On write failure the uncommitted list file is cleaned up best-effort.
	file, err := os.Create(path)
	if err != nil {
		return err
	}
	if err := gob.NewEncoder(file).Encode(records); err != nil {
		_ = file.Close()
		_ = os.Remove(path)
		return err
	}
	if err := file.Sync(); err != nil {
		_ = file.Close()
		_ = os.Remove(path)
		return err
	}
	if err := file.Close(); err != nil {
		_ = os.Remove(path)
		return err
	}
	return nil
}

func readListFile(path string) ([]record, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	var records []record
	if err := gob.NewDecoder(file).Decode(&records); err != nil {
		// A read-only close cannot change the decode failure.
		_ = file.Close()
		return nil, err
	}
	if err := file.Close(); err != nil {
		return nil, err
	}
	return records, nil
}

func writeManifest(dir string, manifest diskManifest) error {
	// Pre-rename failures clean up the uncommitted temp manifest best-effort.
	data, err := json.Marshal(manifest)
	if err != nil {
		return err
	}
	temp := filepath.Join(dir, manifestTempName)
	file, err := os.Create(temp)
	if err != nil {
		return err
	}
	if _, err := file.Write(data); err != nil {
		_ = file.Close()
		_ = os.Remove(temp)
		return err
	}
	if err := file.Sync(); err != nil {
		_ = file.Close()
		_ = os.Remove(temp)
		return err
	}
	if err := file.Close(); err != nil {
		_ = os.Remove(temp)
		return err
	}
	if err := os.Rename(temp, filepath.Join(dir, manifestName)); err != nil {
		_ = os.Remove(temp)
		return err
	}
	// The rename already committed the manifest; directory open, sync, and close
	// failures are best-effort so callers keep the new manifest's files.
	dirFile, err := os.Open(dir)
	if err != nil {
		return nil
	}
	_ = dirFile.Sync()
	_ = dirFile.Close()
	return nil
}
