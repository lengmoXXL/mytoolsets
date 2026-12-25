package v1

import (
	"errors"
	"math/bits"
	"sort"
	"sync/atomic"
	"time"
)

const (
	maxHeight             = 32
	defaultMaxActiveNodes = 1024
	defaultSortedListSize = 1024
	defaultCheckInterval  = 10 * time.Millisecond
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
	Index uint64
	Type  OpType
	Value interface{}
}

type record struct {
	Key   string
	Index uint64
	Type  OpType
	Value interface{}
}

type node struct {
	record
	next [maxHeight]atomic.Pointer[node]
}

type Skiplist struct {
	head  *node
	seqno *atomic.Uint64
	size  atomic.Int64
}

func NewSkiplist() *Skiplist {
	return newSkiplistWithSeqno(new(atomic.Uint64))
}

func newSkiplistWithSeqno(seqno *atomic.Uint64) *Skiplist {
	return &Skiplist{head: &node{}, seqno: seqno}
}

func (s *Skiplist) Write(kvs []KV) error {
	if len(kvs) == 0 {
		return nil
	}
	last := make(map[string]int, len(kvs))
	for i, kv := range kvs {
		last[kv.Key] = i
	}
	// Increment the sequence number.
	seqno := s.seqno.Add(1)
	for i, kv := range kvs {
		if last[kv.Key] != i {
			continue
		}
		value := kv.Value
		if kv.Type == OpDelete {
			value = nil
		}
		n := &node{record: record{
			Key:   kv.Key,
			Index: seqno,
			Type:  kv.Type,
			Value: value,
		}}
		s.insert(n, heightFor(seqno, kv.Key))
		s.size.Add(1)
	}
	return nil
}

type ScanOption func(*scanOptions)

type scanOptions struct {
	end      string
	hasEnd   bool
	seqBegin uint64
	seqEnd   int64
}

func WithEnd(end string) ScanOption {
	return func(o *scanOptions) {
		o.end = end
		o.hasEnd = true
	}
}

func WithSeqBegin(begin uint64) ScanOption {
	return func(o *scanOptions) {
		o.seqBegin = begin
	}
}

func WithSeqEnd(end int64) ScanOption {
	return func(o *scanOptions) {
		o.seqEnd = end
	}
}

func parseScanOptions(opts []ScanOption) scanOptions {
	o := scanOptions{seqEnd: -1}
	for _, opt := range opts {
		opt(&o)
	}
	return o
}

func (o scanOptions) emptyRange(key string) bool {
	return (o.hasEnd && key >= o.end) || (o.seqEnd >= 0 && o.seqBegin > uint64(o.seqEnd))
}

func (o scanOptions) includes(index uint64) bool {
	return index >= o.seqBegin && (o.seqEnd < 0 || index <= uint64(o.seqEnd))
}

func (o scanOptions) appendOp(res map[string][]Op, r record) bool {
	if o.hasEnd && r.Key >= o.end {
		return false
	}
	if o.includes(r.Index) {
		res[r.Key] = append(res[r.Key], Op{Index: r.Index, Type: r.Type, Value: r.Value})
	}
	return true
}

func (s *Skiplist) Scan(key string, opts ...ScanOption) map[string][]Op {
	o := parseScanOptions(opts)
	res := make(map[string][]Op)
	if o.emptyRange(key) {
		return res
	}
	pred := s.head
	var cur *node
	for lvl := maxHeight - 1; lvl >= 0; lvl-- {
		cur = pred.next[lvl].Load()
		for cur != nil && cur.Key < key {
			pred = cur
			cur = pred.next[lvl].Load()
		}
	}
	for n := cur; n != nil; n = n.next[0].Load() {
		if !o.appendOp(res, n.record) {
			break
		}
	}
	return res
}

func (s *Skiplist) insert(n *node, height int) {
	preds := make([]*node, height)
	succs := make([]*node, height)
	for lvl := 0; lvl < height; {
		s.find(n, height, preds, succs)
		n.next[lvl].Store(succs[lvl])
		if preds[lvl].next[lvl].CompareAndSwap(succs[lvl], n) {
			lvl++
		}
	}
}

func (s *Skiplist) find(n *node, height int, preds, succs []*node) {
	pred := s.head
	for lvl := maxHeight - 1; lvl >= 0; lvl-- {
		succ := pred.next[lvl].Load()
		for succ != nil && recordLess(succ.record, n.record) {
			pred = succ
			succ = pred.next[lvl].Load()
		}
		if lvl < height {
			preds[lvl] = pred
			succs[lvl] = succ
		}
	}
}

func recordLess(a, b record) bool {
	if a.Key != b.Key {
		return a.Key < b.Key
	}
	return a.Index > b.Index
}

// The deterministic hash avoids shared random state in the lock-free write
// path; the key varies heights within one batch, and seqno varies heights for
// the same key across batches.
func heightFor(seqno uint64, key string) int {
	const (
		fnvOffset = 14695981039346656037
		fnvPrime  = 1099511628211
	)
	h := uint64(fnvOffset)
	h ^= seqno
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

func (s *Skiplist) snapshot() []record {
	records := make([]record, 0, s.size.Load())
	for n := s.head.next[0].Load(); n != nil; n = n.next[0].Load() {
		records = append(records, n.record)
	}
	return records
}

type sortedList struct {
	records []record
}

func (s *sortedList) Scan(key string, opts ...ScanOption) map[string][]Op {
	o := parseScanOptions(opts)
	res := make(map[string][]Op)
	if o.emptyRange(key) {
		return res
	}
	start := sort.Search(len(s.records), func(i int) bool {
		return s.records[i].Key >= key
	})
	for _, r := range s.records[start:] {
		if !o.appendOp(res, r) {
			break
		}
	}
	return res
}

type ReadOnlyList interface {
	Scan(key string, opts ...ScanOption) map[string][]Op
}

type WritableList interface {
	ReadOnlyList
	Write(kvs []KV) error
}

type DB interface {
	WritableList
	Close() error
}

type Config struct {
	MaxActiveNodes int
	SortedListSize int
	CheckInterval  time.Duration
}

type dbState struct {
	active   *Skiplist
	readonly []*Skiplist
	sorted   []ReadOnlyList
}

type db struct {
	seqno *atomic.Uint64
	state atomic.Pointer[dbState]
	// writers tracks in-flight DB.Write calls; compaction waits for zero so
	// every frozen skiplist is quiescent before snapshotting.
	writers        atomic.Int64
	maxActiveNodes int64
	sortedListSize int
	checkInterval  time.Duration
	stop           chan struct{}
	done           chan struct{}
	closed         atomic.Bool
}

func NewDB(cfg Config) DB {
	if cfg.MaxActiveNodes <= 0 {
		cfg.MaxActiveNodes = defaultMaxActiveNodes
	}
	if cfg.SortedListSize <= 0 {
		cfg.SortedListSize = defaultSortedListSize
	}
	if cfg.CheckInterval <= 0 {
		cfg.CheckInterval = defaultCheckInterval
	}
	seqno := new(atomic.Uint64)
	d := &db{
		seqno:          seqno,
		maxActiveNodes: int64(cfg.MaxActiveNodes),
		sortedListSize: cfg.SortedListSize,
		checkInterval:  cfg.CheckInterval,
		stop:           make(chan struct{}),
		done:           make(chan struct{}),
	}
	d.state.Store(&dbState{active: newSkiplistWithSeqno(seqno)})
	go d.background()
	return d
}

func (d *db) Write(kvs []KV) error {
	if d.closed.Load() {
		return errClosed
	}
	// Increment before loading state so compaction cannot freeze and compact
	// the selected active skiplist while this write is in flight.
	d.writers.Add(1)
	defer d.writers.Add(-1)
	return d.state.Load().active.Write(kvs)
}

func (d *db) Scan(key string, opts ...ScanOption) map[string][]Op {
	st := d.state.Load()
	lists := make([]ReadOnlyList, 0, 1+len(st.readonly)+len(st.sorted))
	lists = append(lists, st.active)
	for _, sl := range st.readonly {
		lists = append(lists, sl)
	}
	lists = append(lists, st.sorted...)

	res := make(map[string][]Op)
	for _, list := range lists {
		part := list.Scan(key, opts...)
		for k, ops := range part {
			res[k] = append(res[k], ops...)
		}
	}
	for _, ops := range res {
		sort.Slice(ops, func(i, j int) bool {
			return ops[i].Index > ops[j].Index
		})
	}
	return res
}

func (d *db) Close() error {
	if !d.closed.CompareAndSwap(false, true) {
		<-d.done
		return nil
	}
	close(d.stop)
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
	readonly := make([]*Skiplist, len(cur.readonly), len(cur.readonly)+1)
	copy(readonly, cur.readonly)
	readonly = append(readonly, cur.active)
	d.state.Store(&dbState{
		active:   newSkiplistWithSeqno(d.seqno),
		readonly: readonly,
		sorted:   cur.sorted,
	})
}

func (d *db) compact() {
	st := d.state.Load()
	if len(st.readonly) <= 1 || d.writers.Load() != 0 {
		return
	}
	var records []record
	for _, sl := range st.readonly {
		records = append(records, sl.snapshot()...)
	}
	sort.Slice(records, func(i, j int) bool {
		return recordLess(records[i], records[j])
	})
	kept := records[:0]
	for i := 0; i < len(records); {
		key := records[i].Key
		deleted := false
		for ; i < len(records) && records[i].Key == key; i++ {
			r := records[i]
			if r.Type == OpDelete {
				deleted = true
			} else if deleted {
				continue
			}
			kept = append(kept, r)
		}
	}
	records = kept
	var lists []ReadOnlyList
	for len(records) > 0 {
		end := min(d.sortedListSize, len(records))
		lists = append(lists, &sortedList{records: append([]record(nil), records[:end]...)})
		records = records[end:]
	}
	sorted := make([]ReadOnlyList, 0, len(st.sorted)+len(lists))
	sorted = append(sorted, st.sorted...)
	sorted = append(sorted, lists...)
	d.state.Store(&dbState{
		active: st.active,
		sorted: sorted,
	})
}
