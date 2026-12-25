package v1

import (
	"math/bits"
	"sort"
	"sync/atomic"
)

const maxHeight = 32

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

// Skiplist is a lock-free, purely in-memory skiplist map.
type Skiplist struct {
	head  *node
	seqno *atomic.Uint64
}

// NewSkiplist returns an empty Skiplist with its own sequence counter.
func NewSkiplist() *Skiplist {
	return newSkiplistWithSeqno(new(atomic.Uint64))
}

func newSkiplistWithSeqno(seqno *atomic.Uint64) *Skiplist {
	return &Skiplist{head: &node{}, seqno: seqno}
}

// Write appends a batch of operations sharing one sequence number and inserts
// them into the skiplist without locks. Within a batch, duplicate keys are
// collapsed last-wins.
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

// WithEnd limits Scan to keys less than end.
func WithEnd(end string) ScanOption {
	return func(o *scanOptions) {
		o.end = end
		o.hasEnd = true
	}
}

// WithSeqBegin includes records with index >= begin.
func WithSeqBegin(begin uint64) ScanOption {
	return func(o *scanOptions) {
		o.seqBegin = begin
	}
}

// WithSeqEnd includes records with index <= end. A negative end means no upper
// bound.
func WithSeqEnd(end int64) ScanOption {
	return func(o *scanOptions) {
		o.seqEnd = end
	}
}

// Scan returns all operations for keys starting at key, grouped by key.
// Operations for each key are ordered by descending index. By default the key
// range is unbounded and the sequence range includes all records.
func (m *Skiplist) Scan(key string, opts ...ScanOption) map[string][]Op {
	cfg := scanOptions{seqEnd: -1}
	for _, opt := range opts {
		opt(&cfg)
	}
	res := make(map[string][]Op)
	if cfg.hasEnd && key >= cfg.end {
		return res
	}
	if cfg.seqEnd >= 0 && cfg.seqBegin > uint64(cfg.seqEnd) {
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
		if cfg.hasEnd && n.key >= cfg.end {
			break
		}
		if n.index < cfg.seqBegin {
			continue
		}
		if cfg.seqEnd >= 0 && n.index > uint64(cfg.seqEnd) {
			continue
		}
		res[n.key] = append(res[n.key], Op{
			Index: n.index,
			Type:  n.typ,
			Value: n.value,
		})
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

func less(a, b *node) bool {
	if a.key != b.key {
		return a.key < b.key
	}
	return a.index > b.index
}

// heightFor picks a skiplist height from a deterministic hash of seqno and key.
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

type ReadOnlySkiplist interface {
	Scan(key string, opts ...ScanOption) map[string][]Op
}

type WritableSkiplist interface {
	ReadOnlySkiplist
	Write(kvs []KV) error
}

type DB interface {
	WritableSkiplist
	Rotate()
}

type dbState struct {
	active   WritableSkiplist
	readonly []ReadOnlySkiplist
}

type db struct {
	seqno *atomic.Uint64
	state atomic.Pointer[dbState]
}

// NewDB returns an empty DB with one writable skiplist.
func NewDB() DB {
	seqno := new(atomic.Uint64)
	d := &db{seqno: seqno}
	d.state.Store(&dbState{active: newSkiplistWithSeqno(seqno)})
	return d
}

func (d *db) Write(kvs []KV) error {
	return d.state.Load().active.Write(kvs)
}

func (d *db) Rotate() {
	for {
		cur := d.state.Load()
		readonly := make([]ReadOnlySkiplist, len(cur.readonly), len(cur.readonly)+1)
		copy(readonly, cur.readonly)
		readonly = append(readonly, cur.active)
		next := &dbState{
			active:   newSkiplistWithSeqno(d.seqno),
			readonly: readonly,
		}
		if d.state.CompareAndSwap(cur, next) {
			return
		}
	}
}

func (d *db) Scan(key string, opts ...ScanOption) map[string][]Op {
	st := d.state.Load()
	lists := make([]ReadOnlySkiplist, 0, len(st.readonly)+1)
	lists = append(lists, st.active)
	lists = append(lists, st.readonly...)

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
