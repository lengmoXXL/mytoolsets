package v1

import (
	"errors"
	"math/bits"
	"sort"
	"sync/atomic"
	"time"
)

const (
	maxHeight               = 32
	defaultMaxActiveNodes   = 1024
	defaultSortedListSize   = 1024
	defaultSortedListLevels = 3
	defaultCheckInterval    = 10 * time.Millisecond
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
		o.versionEnd = end
	}
}

// DB is an in-memory LSM store safe for concurrent use.
type DB interface {
	// Write stores kvs at one shared version; empty batches do not advance the version.
	Write(kvs []KV) error
	// Scan returns entries with key >= start, each key's ops ordered by descending
	// version. Versions older than a key's newest tombstone may be absent after compaction.
	Scan(start string, opts ...ScanOption) map[string][]Op
	// Close stops background work, fails later writes, and is safe to call repeatedly.
	Close() error
}

// Config configures NewDB; non-positive fields use defaults.
type Config struct {
	MaxActiveNodes   int
	SortedListSize   int
	SortedListLevels int
	CheckInterval    time.Duration
}

type scanOptions struct {
	end          string
	hasEnd       bool
	versionBegin uint64
	versionEnd   int64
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

func (s *skipList) Write(version uint64, kvs []KV) {
	if len(kvs) == 0 {
		return
	}
	last := make(map[string]int, len(kvs))
	for i, kv := range kvs {
		last[kv.Key] = i
	}
	for i, kv := range kvs {
		if last[kv.Key] != i {
			continue
		}
		value := kv.Value
		if kv.Type == OpDelete {
			value = nil
		}
		n := &node{record: record{
			Key: kv.Key,
			Op: Op{
				Version: version,
				Type:    kv.Type,
				Value:   value,
			},
		}}
		s.insert(n, heightFor(version, kv.Key))
		s.size.Add(1)
	}
}

func parseScanOptions(opts []ScanOption) scanOptions {
	o := scanOptions{versionEnd: -1}
	for _, opt := range opts {
		opt(&o)
	}
	return o
}

func (o scanOptions) emptyRange(start string) bool {
	return (o.hasEnd && start >= o.end) || (o.versionEnd >= 0 && o.versionBegin > uint64(o.versionEnd))
}

func (o scanOptions) includes(version uint64) bool {
	return version >= o.versionBegin && (o.versionEnd < 0 || version <= uint64(o.versionEnd))
}

func (o scanOptions) appendOp(res map[string][]Op, r record) {
	if o.includes(r.Version) {
		res[r.Key] = append(res[r.Key], r.Op)
	}
}

func (s *skipList) Scan(start string, opts ...ScanOption) map[string][]Op {
	o := parseScanOptions(opts)
	res := make(map[string][]Op)
	if o.emptyRange(start) {
		return res
	}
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
		o.appendOp(res, n.record)
	}
	return res
}

func (s *skipList) insert(n *node, height int) {
	for lvl := 0; lvl < height; {
		pred, succ := s.find(n, lvl)
		n.next[lvl].Store(succ)
		if pred.next[lvl].CompareAndSwap(succ, n) {
			lvl++
		}
	}
}

func (s *skipList) find(n *node, level int) (*node, *node) {
	pred := s.head
	var succ *node
	for lvl := maxHeight - 1; lvl >= level; lvl-- {
		succ = pred.next[lvl].Load()
		for succ != nil && recordLess(succ.record, n.record) {
			pred = succ
			succ = pred.next[lvl].Load()
		}
	}
	return pred, succ
}

func recordLess(a, b record) bool {
	if a.Key != b.Key {
		return a.Key < b.Key
	}
	return a.Version > b.Version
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

func (s *skipList) records() []record {
	records := make([]record, 0, s.size.Load())
	for n := s.head.next[0].Load(); n != nil; n = n.next[0].Load() {
		records = append(records, n.record)
	}
	return records
}

type sortedList struct {
	records []record
}

func (s *sortedList) scanInto(res map[string][]Op, start string, o scanOptions) {
	first := sort.Search(len(s.records), func(i int) bool {
		return s.records[i].Key >= start
	})
	for _, r := range s.records[first:] {
		if o.hasEnd && r.Key >= o.end {
			break
		}
		o.appendOp(res, r)
	}
}

func (s *sortedList) minKey() string {
	return s.records[0].Key
}

func (s *sortedList) maxKey() string {
	return s.records[len(s.records)-1].Key
}

type level struct {
	lists []*sortedList
}

func (l level) Scan(start string, opts ...ScanOption) map[string][]Op {
	o := parseScanOptions(opts)
	res := make(map[string][]Op)
	if o.emptyRange(start) || len(l.lists) == 0 {
		return res
	}
	first := sort.Search(len(l.lists), func(i int) bool {
		return l.lists[i].maxKey() >= start
	})
	for _, list := range l.lists[first:] {
		if o.hasEnd && list.minKey() >= o.end {
			break
		}
		list.scanInto(res, start, o)
	}
	return res
}

type scanSource interface {
	Scan(start string, opts ...ScanOption) map[string][]Op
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
		stop:           make(chan struct{}),
		done:           make(chan struct{}),
	}
	d.state.Store(&dbState{
		active: newSkipList(),
		levels: make([]level, cfg.SortedListLevels),
	})
	go d.background()
	return d
}

func (d *db) Write(kvs []KV) error {
	if d.closed.Load() {
		return errClosed
	}
	if len(kvs) == 0 {
		return nil
	}
	// Increment before loading state so if this write's skiplist becomes read-only
	// meanwhile, compaction waits for the write before snapshotting it.
	d.writers.Add(1)
	defer d.writers.Add(-1)
	// Increment the version.
	version := d.dbVersion.Add(1)
	d.state.Load().active.Write(version, kvs)
	return nil
}

func (d *db) Scan(start string, opts ...ScanOption) map[string][]Op {
	st := d.state.Load()
	sources := make([]scanSource, 0, 1+len(st.readOnly)+len(st.levels))
	sources = append(sources, st.active)
	for _, skipList := range st.readOnly {
		sources = append(sources, skipList)
	}
	for i := range st.levels {
		sources = append(sources, st.levels[i])
	}

	res := make(map[string][]Op)
	for _, source := range sources {
		part := source.Scan(start, opts...)
		for k, ops := range part {
			res[k] = append(res[k], ops...)
		}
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
			d.maintain()
		}
	}
}

func (d *db) maintain() {
	st := d.state.Load()
	if st.active.size.Load() >= d.maxActiveNodes {
		d.rotate()
	}
	d.compact()
}

func (d *db) rotate() {
	cur := d.state.Load()
	readOnly := make([]*skipList, len(cur.readOnly), len(cur.readOnly)+1)
	copy(readOnly, cur.readOnly)
	readOnly = append(readOnly, cur.active)
	d.state.Store(&dbState{
		active:   newSkipList(),
		readOnly: readOnly,
		levels:   cur.levels,
	})
}

func (d *db) compact() {
	st := d.state.Load()
	// Compact once two read-only skiplists are available and no write is in flight.
	if len(st.readOnly) <= 1 || d.writers.Load() != 0 {
		return
	}
	var incoming []record
	for _, skipList := range st.readOnly {
		incoming = append(incoming, skipList.records()...)
	}
	levels := append([]level(nil), st.levels...)
	if len(incoming) > 0 {
		records := compactRecords(incoming)
		levels[0] = level{lists: d.mergeLists(levels[0].lists, &sortedList{records: records})}
	}
	for i := 0; i+1 < len(levels); i++ {
		budget := d.sortedListSize << i
		for {
			total := 0
			for _, list := range levels[i].lists {
				total += len(list.records)
			}
			if total <= budget || len(levels[i].lists) == 0 {
				break
			}
			picked := d.pickList(levels[i], levels[i+1])
			selected := levels[i].lists[picked]
			remaining := make([]*sortedList, 0, len(levels[i].lists)-1)
			remaining = append(remaining, levels[i].lists[:picked]...)
			remaining = append(remaining, levels[i].lists[picked+1:]...)
			levels[i] = level{lists: remaining}
			levels[i+1] = level{lists: d.mergeLists(levels[i+1].lists, selected)}
		}
	}
	d.state.Store(&dbState{
		active: st.active,
		levels: levels,
	})
}

func (d *db) mergeLists(next []*sortedList, incoming *sortedList) []*sortedList {
	smallest := incoming.minKey()
	largest := incoming.maxKey()
	lo := sort.Search(len(next), func(i int) bool {
		return next[i].maxKey() >= smallest
	})
	hi := lo
	for hi < len(next) && next[hi].minKey() <= largest {
		hi++
	}
	combined := make([]*sortedList, 0, 1+hi-lo)
	combined = append(combined, incoming)
	combined = append(combined, next[lo:hi]...)
	outputs := d.compactLists(combined)
	result := make([]*sortedList, 0, len(next)-(hi-lo)+len(outputs))
	result = append(result, next[:lo]...)
	result = append(result, outputs...)
	result = append(result, next[hi:]...)
	return result
}

func (d *db) compactLists(lists []*sortedList) []*sortedList {
	var records []record
	for _, list := range lists {
		records = append(records, list.records...)
	}
	records = compactRecords(records)
	result := make([]*sortedList, 0, (len(records)+d.sortedListSize-1)/d.sortedListSize)
	for len(records) > 0 {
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
		result = append(result, &sortedList{records: append([]record(nil), records[:end]...)})
		records = records[end:]
	}
	return result
}

func (d *db) pickList(current level, next level) int {
	best := 0
	bestOverlap, bestOwn := 0, 1
	for i, list := range current.lists {
		smallest := list.minKey()
		largest := list.maxKey()
		overlap := 0
		for _, nextList := range next.lists {
			lo := sort.Search(len(nextList.records), func(j int) bool {
				return nextList.records[j].Key >= smallest
			})
			hi := sort.Search(len(nextList.records), func(j int) bool {
				return nextList.records[j].Key > largest
			})
			overlap += hi - lo
		}
		own := len(list.records)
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
		return recordLess(records[i], records[j])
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
