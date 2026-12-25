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

type node struct {
	key   string
	index uint64
	typ   OpType
	value interface{}
	next  [maxHeight]atomic.Pointer[node]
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

func (m *Skiplist) Write(kvs []KV) error {
	if len(kvs) == 0 {
		return nil
	}
	last := make(map[string]int, len(kvs))
	for i, kv := range kvs {
		last[kv.Key] = i
	}
	// Increment the sequence number.
	seqno := m.seqno.Add(1)
	for i, kv := range kvs {
		if last[kv.Key] != i {
			continue
		}
		value := kv.Value
		if kv.Type == OpDelete {
			value = nil
		}
		n := &node{
			key:   kv.Key,
			index: seqno,
			typ:   kv.Type,
			value: value,
		}
		m.insert(n, heightFor(seqno, kv.Key))
		m.size.Add(1)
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
	cfg := scanOptions{seqEnd: -1}
	for _, opt := range opts {
		opt(&cfg)
	}
	return cfg
}

func (o scanOptions) emptyRange(key string) bool {
	return (o.hasEnd && key >= o.end) || (o.seqEnd >= 0 && o.seqBegin > uint64(o.seqEnd))
}

func (o scanOptions) includes(index uint64) bool {
	return index >= o.seqBegin && (o.seqEnd < 0 || index <= uint64(o.seqEnd))
}

func (o scanOptions) appendOp(res map[string][]Op, key string, index uint64, typ OpType, value interface{}) bool {
	if o.hasEnd && key >= o.end {
		return false
	}
	if o.includes(index) {
		res[key] = append(res[key], Op{Index: index, Type: typ, Value: value})
	}
	return true
}

func (m *Skiplist) Scan(key string, opts ...ScanOption) map[string][]Op {
	cfg := parseScanOptions(opts)
	res := make(map[string][]Op)
	if cfg.emptyRange(key) {
		return res
	}
	pred := m.head
	var cur *node
	for lvl := maxHeight - 1; lvl >= 0; lvl-- {
		cur = pred.next[lvl].Load()
		for cur != nil && cur.key < key {
			pred = cur
			cur = pred.next[lvl].Load()
		}
	}
	for n := cur; n != nil; n = n.next[0].Load() {
		if !cfg.appendOp(res, n.key, n.index, n.typ, n.value) {
			break
		}
	}
	return res
}

func (m *Skiplist) insert(n *node, height int) {
	preds := make([]*node, height)
	succs := make([]*node, height)
	for lvl := 0; lvl < height; {
		m.find(n, height, preds, succs)
		n.next[lvl].Store(succs[lvl])
		if preds[lvl].next[lvl].CompareAndSwap(succs[lvl], n) {
			lvl++
		}
	}
}

func (m *Skiplist) find(n *node, height int, preds, succs []*node) {
	pred := m.head
	for lvl := maxHeight - 1; lvl >= 0; lvl-- {
		succ := pred.next[lvl].Load()
		for succ != nil && less(succ, n) {
			pred = succ
			succ = pred.next[lvl].Load()
		}
		if lvl < height {
			preds[lvl] = pred
			succs[lvl] = succ
		}
	}
}

func keyIndexLess(aKey string, aIndex uint64, bKey string, bIndex uint64) bool {
	if aKey != bKey {
		return aKey < bKey
	}
	return aIndex > bIndex
}

func less(a, b *node) bool {
	return keyIndexLess(a.key, a.index, b.key, b.index)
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
	height := bits.TrailingZeros64(h) + 1
	if height > maxHeight {
		height = maxHeight
	}
	return height
}

func (m *Skiplist) snapshot() []record {
	records := make([]record, 0, m.size.Load())
	for n := m.head.next[0].Load(); n != nil; n = n.next[0].Load() {
		records = append(records, record{
			key:   n.key,
			index: n.index,
			typ:   n.typ,
			value: n.value,
		})
	}
	return records
}

type record struct {
	key   string
	index uint64
	typ   OpType
	value interface{}
}

type sortedList struct {
	records []record
}

func (s *sortedList) Scan(key string, opts ...ScanOption) map[string][]Op {
	cfg := parseScanOptions(opts)
	res := make(map[string][]Op)
	if cfg.emptyRange(key) {
		return res
	}
	start := sort.Search(len(s.records), func(i int) bool {
		return s.records[i].key >= key
	})
	for _, r := range s.records[start:] {
		if !cfg.appendOp(res, r.key, r.index, r.typ, r.value) {
			break
		}
	}
	return res
}

type ReadOnlySkiplist interface {
	Scan(key string, opts ...ScanOption) map[string][]Op
}

type WritableSkiplist interface {
	ReadOnlySkiplist
	Write(kvs []KV) error
}

type DB interface {
	WritableSkiplist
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
	sorted   []ReadOnlySkiplist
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
	lists := make([]ReadOnlySkiplist, 0, 1+len(st.readonly)+len(st.sorted))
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
		st = d.state.Load()
	}
	if len(st.readonly) > 1 && d.writers.Load() == 0 {
		d.compact()
	}
}

func (d *db) rotate() {
	for {
		cur := d.state.Load()
		readonly := make([]*Skiplist, len(cur.readonly), len(cur.readonly)+1)
		copy(readonly, cur.readonly)
		readonly = append(readonly, cur.active)
		next := &dbState{
			active:   newSkiplistWithSeqno(d.seqno),
			readonly: readonly,
			sorted:   cur.sorted,
		}
		if d.state.CompareAndSwap(cur, next) {
			return
		}
	}
}

func (d *db) compact() {
	for {
		st := d.state.Load()
		if len(st.readonly) <= 1 || d.writers.Load() != 0 {
			return
		}
		var records []record
		for _, sl := range st.readonly {
			records = append(records, sl.snapshot()...)
		}
		sort.Slice(records, func(i, j int) bool {
			return keyIndexLess(records[i].key, records[i].index, records[j].key, records[j].index)
		})
		kept := records[:0]
		for i := 0; i < len(records); {
			key := records[i].key
			deleted := false
			for ; i < len(records) && records[i].key == key; i++ {
				r := records[i]
				if r.typ == OpDelete {
					deleted = true
				} else if deleted {
					continue
				}
				kept = append(kept, r)
			}
		}
		records = kept
		var lists []ReadOnlySkiplist
		for len(records) > 0 {
			end := d.sortedListSize
			if end > len(records) {
				end = len(records)
			}
			lists = append(lists, &sortedList{records: append([]record(nil), records[:end]...)})
			records = records[end:]
		}
		sorted := make([]ReadOnlySkiplist, 0, len(st.sorted)+len(lists))
		sorted = append(sorted, st.sorted...)
		sorted = append(sorted, lists...)
		next := &dbState{
			active: st.active,
			sorted: sorted,
		}
		if d.state.CompareAndSwap(st, next) {
			return
		}
	}
}
