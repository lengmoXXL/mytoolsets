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

var errClosed = errors.New("memlsm: db is closed")

type OpType uint8

const (
	OpPut OpType = iota
	OpDelete
)

type KV struct {
	Key   string
	Type  OpType
	Value interface{}
}

type Op struct {
	Version uint64
	Type    OpType
	Value   interface{}
}

type record struct {
	Key     string
	Version uint64
	Type    OpType
	Value   interface{}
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
			Key:     kv.Key,
			Version: version,
			Type:    kv.Type,
			Value:   value,
		}}
		height := heightFor(version, kv.Key)
		preds := make([]*node, height)
		succs := make([]*node, height)
		for lvl := 0; lvl < height; {
			s.find(n, height, preds, succs)
			n.next[lvl].Store(succs[lvl])
			if preds[lvl].next[lvl].CompareAndSwap(succs[lvl], n) {
				lvl++
			}
		}
		s.size.Add(1)
	}
}

type ScanOption func(*scanOptions)

type scanOptions struct {
	end          string
	hasEnd       bool
	versionBegin uint64
	versionEnd   int64
}

func WithEnd(end string) ScanOption {
	return func(o *scanOptions) {
		o.end = end
		o.hasEnd = true
	}
}

func WithVersionBegin(begin uint64) ScanOption {
	return func(o *scanOptions) {
		o.versionBegin = begin
	}
}

func WithVersionEnd(end int64) ScanOption {
	return func(o *scanOptions) {
		o.versionEnd = end
	}
}

func scanRecords(records []record, key string, opts ...ScanOption) map[string][]Op {
	o := scanOptions{versionEnd: -1}
	for _, opt := range opts {
		opt(&o)
	}
	res := make(map[string][]Op)
	if (o.hasEnd && key >= o.end) || (o.versionEnd >= 0 && o.versionBegin > uint64(o.versionEnd)) {
		return res
	}
	start := sort.Search(len(records), func(i int) bool {
		return records[i].Key >= key
	})
	for _, r := range records[start:] {
		if o.hasEnd && r.Key >= o.end {
			break
		}
		if r.Version >= o.versionBegin && (o.versionEnd < 0 || r.Version <= uint64(o.versionEnd)) {
			res[r.Key] = append(res[r.Key], Op{Version: r.Version, Type: r.Type, Value: r.Value})
		}
	}
	return res
}

func (s *skipList) Scan(key string, opts ...ScanOption) map[string][]Op {
	pred := s.head
	var cur *node
	for lvl := maxHeight - 1; lvl >= 0; lvl-- {
		cur = pred.next[lvl].Load()
		for cur != nil && cur.Key < key {
			pred = cur
			cur = pred.next[lvl].Load()
		}
	}
	var records []record
	for n := cur; n != nil; n = n.next[0].Load() {
		records = append(records, n.record)
	}
	return scanRecords(records, key, opts...)
}

func (s *skipList) find(n *node, height int, preds, succs []*node) {
	pred := s.head
	for lvl := maxHeight - 1; lvl >= 0; lvl-- {
		succ := pred.next[lvl].Load()
		for succ != nil && (succ.Key < n.Key || (succ.Key == n.Key && succ.Version > n.Version)) {
			pred = succ
			succ = pred.next[lvl].Load()
		}
		if lvl < height {
			preds[lvl] = pred
			succs[lvl] = succ
		}
	}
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

type sortedList struct {
	records []record
}

type level struct {
	lists []*sortedList
}

func (l level) Scan(key string, opts ...ScanOption) map[string][]Op {
	start, end := 0, len(l.lists)
	for start < end {
		mid := (start + end) / 2
		records := l.lists[mid].records
		if records[len(records)-1].Key < key {
			start = mid + 1
		} else {
			end = mid
		}
	}
	var records []record
	for _, list := range l.lists[start:] {
		records = append(records, list.records...)
	}
	return scanRecords(records, key, opts...)
}

type readOnlyList interface {
	Scan(key string, opts ...ScanOption) map[string][]Op
}

type DB interface {
	readOnlyList
	Write(kvs []KV) error
	Close() error
}

type Config struct {
	MaxActiveNodes   int
	SortedListSize   int
	SortedListLevels int
	CheckInterval    time.Duration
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
	// every frozen skiplist is quiescent before snapshotting.
	writers          atomic.Int64
	maxActiveNodes   int64
	sortedListSize   int
	sortedListLevels int
	checkInterval    time.Duration
	stop             chan struct{}
	done             chan struct{}
	closed           atomic.Bool
}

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
		maxActiveNodes:   int64(cfg.MaxActiveNodes),
		sortedListSize:   cfg.SortedListSize,
		sortedListLevels: cfg.SortedListLevels,
		checkInterval:    cfg.CheckInterval,
		stop:             make(chan struct{}),
		done:             make(chan struct{}),
	}
	d.state.Store(&dbState{
		active: newSkipList(),
		levels: make([]level, d.sortedListLevels),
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
	// Increment before loading state so compaction cannot freeze and compact
	// the selected active skiplist while this write is in flight.
	d.writers.Add(1)
	defer d.writers.Add(-1)
	version := d.dbVersion.Add(1)
	d.state.Load().active.Write(version, kvs)
	return nil
}

func (d *db) Scan(key string, opts ...ScanOption) map[string][]Op {
	st := d.state.Load()
	lists := make([]readOnlyList, 0, 1+len(st.readOnly)+len(st.levels))
	lists = append(lists, st.active)
	for _, sl := range st.readOnly {
		lists = append(lists, sl)
	}
	for _, lvl := range st.levels {
		lists = append(lists, lvl)
	}

	res := make(map[string][]Op)
	for _, list := range lists {
		part := list.Scan(key, opts...)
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
	defer ticker.Stop()
	defer close(d.done)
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
	st := d.state.Load()
	if len(st.readOnly) <= 1 || d.writers.Load() != 0 {
		return
	}
	var incoming []record
	for _, sl := range st.readOnly {
		for n := sl.head.next[0].Load(); n != nil; n = n.next[0].Load() {
			incoming = append(incoming, n.record)
		}
	}
	levels := append([]level(nil), st.levels...)
	for i := range levels {
		var levelRecords []record
		for _, list := range levels[i].lists {
			levelRecords = append(levelRecords, list.records...)
		}
		records := compactRecords(append(incoming, levelRecords...))
		// The whole-level budget doubles per level; overflow empties the level
		// and cascades its records down, with the last level absorbing all.
		levelBudget := d.sortedListSize << i
		if i < len(levels)-1 && len(records) > levelBudget {
			levels[i] = level{}
			incoming = records
			continue
		}
		levels[i] = d.makeLevel(records)
		break
	}
	d.state.Store(&dbState{
		active: st.active,
		levels: levels,
	})
}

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

func (d *db) makeLevel(records []record) level {
	lists := make([]*sortedList, 0, (len(records)+d.sortedListSize-1)/d.sortedListSize)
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
		lists = append(lists, &sortedList{records: append([]record(nil), records[:end]...)})
		records = records[end:]
	}
	return level{lists: lists}
}
