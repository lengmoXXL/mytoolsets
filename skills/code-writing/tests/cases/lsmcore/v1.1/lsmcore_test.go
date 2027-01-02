package lsmcore

import (
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func mustWrite(t *testing.T, d DB, kvs ...KV) {
	t.Helper()
	if err := d.Write(kvs); err != nil {
		t.Fatalf("Write(%v): %v", kvs, err)
	}
}

type batchScanner interface {
	Scan(start string, opts ...ScanOption) map[string][]Op
}

func (s *skipList) Scan(start string, opts ...ScanOption) map[string][]Op {
	var o scanOptions
	for _, opt := range opts {
		opt(&o)
	}
	res := make(map[string][]Op)
	s.scanInto(res, start, o)
	return res
}

func (l level) Scan(start string, opts ...ScanOption) map[string][]Op {
	var o scanOptions
	for _, opt := range opts {
		opt(&o)
	}
	res := make(map[string][]Op)
	l.scanInto(res, start, o)
	return res
}

func verifyBatchHistory(t *testing.T, source batchScanner, writers, rounds, ownKeys, shared int) {
	t.Helper()
	full := source.Scan("")
	for w := 0; w < writers; w++ {
		batchVersions := make(map[int]uint64)
		for j := 0; j < ownKeys; j++ {
			key := fmt.Sprintf("own-%02d-%02d", w, j)
			ops := full[key]
			if len(ops) != rounds {
				t.Fatalf("%s ops = %d, want %d", key, len(ops), rounds)
			}
			last := ops[0]
			if last.Type != OpPut || last.Value != (rounds-1)*1000+j {
				t.Fatalf("%s newest op = %#v", key, last)
			}
			for i := 1; i < len(ops); i++ {
				if ops[i-1].Version <= ops[i].Version {
					t.Fatalf("%s versions not descending at %d", key, i)
				}
			}
			for _, op := range ops {
				round := op.Value.(int) / 1000
				if prev, ok := batchVersions[round]; ok {
					if prev != op.Version {
						t.Fatalf("writer %d round %d versions differ: %d vs %d", w, round, prev, op.Version)
					}
				} else {
					batchVersions[round] = op.Version
				}
			}
		}
		for r := 1; r < rounds; r++ {
			if batchVersions[r-1] >= batchVersions[r] {
				t.Fatalf("writer %d batch versions not increasing: %d then %d", w, batchVersions[r-1], batchVersions[r])
			}
		}
	}
	for s := 0; s < shared; s++ {
		key := fmt.Sprintf("shared-%02d", s)
		ops := full[key]
		if len(ops) != writers*rounds {
			t.Fatalf("%s ops = %d, want %d", key, len(ops), writers*rounds)
		}
		for i := 1; i < len(ops); i++ {
			if ops[i-1].Version <= ops[i].Version {
				t.Fatalf("%s versions not descending at %d", key, i)
			}
		}
	}
}

func TestWriteBatch(t *testing.T) {
	m := &skipList{head: &node{}}
	m.writeNormalizedBatch(1, normalizeBatch(nil))
	m.writeNormalizedBatch(1, normalizeBatch([]KV{}))
	if got := m.Scan(""); len(got) != 0 {
		t.Fatalf("scan after empty writes = %#v, want empty", got)
	}

	batch := []KV{
		{Key: "b", Type: OpPut, Value: 2},
		{Key: "a", Type: OpPut, Value: 1},
		{Key: "b", Type: OpDelete},
		{Key: "c", Type: OpPut, Value: "three"},
	}
	m.writeNormalizedBatch(1, normalizeBatch(batch))

	got := m.Scan("")
	want := map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: 1}},
		"b": {{Version: 1, Type: OpDelete, Value: nil}},
		"c": {{Version: 1, Type: OpPut, Value: "three"}},
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("scan = %#v, want %#v", got, want)
	}

	m.writeNormalizedBatch(2, normalizeBatch([]KV{
		{Key: "a", Type: OpPut, Value: 10},
		{Key: "a", Type: OpDelete},
		{Key: "d", Type: OpPut, Value: 1},
		{Key: "d", Type: OpPut, Value: 2},
		{Key: "e", Type: OpDelete},
		{Key: "e", Type: OpPut, Value: 5},
	}))
	got = m.Scan("")
	want = map[string][]Op{
		"a": {
			{Version: 2, Type: OpDelete, Value: nil},
			{Version: 1, Type: OpPut, Value: 1},
		},
		"b": {{Version: 1, Type: OpDelete, Value: nil}},
		"c": {{Version: 1, Type: OpPut, Value: "three"}},
		"d": {{Version: 2, Type: OpPut, Value: 2}},
		"e": {{Version: 2, Type: OpPut, Value: 5}},
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("scan = %#v, want %#v", got, want)
	}
}

func TestMultiVersionAndTombstones(t *testing.T) {
	m := &skipList{head: &node{}}
	m.writeNormalizedBatch(1, normalizeBatch([]KV{
		{Key: "k", Type: OpPut, Value: "v1"},
		{Key: "other", Type: OpPut, Value: "x"},
	}))
	m.writeNormalizedBatch(2, normalizeBatch([]KV{
		{Key: "k", Type: OpPut, Value: "v2"},
		{Key: "k", Type: OpDelete},
		{Key: "k", Type: OpPut, Value: "v3"},
	}))
	m.writeNormalizedBatch(3, normalizeBatch([]KV{{Key: "k", Type: OpDelete}}))

	ops := m.Scan("k", WithEnd("l"))["k"]
	want := []Op{
		{Version: 3, Type: OpDelete, Value: nil},
		{Version: 2, Type: OpPut, Value: "v3"},
		{Version: 1, Type: OpPut, Value: "v1"},
	}
	if !reflect.DeepEqual(ops, want) {
		t.Fatalf("ops = %#v, want %#v", ops, want)
	}
	for i := 1; i < len(ops); i++ {
		if ops[i-1].Version <= ops[i].Version {
			t.Fatalf("ops not strictly descending: %d before %d", ops[i-1].Version, ops[i].Version)
		}
	}
	for _, op := range ops {
		if op.Type == OpDelete && op.Value != nil {
			t.Fatalf("delete op value = %#v, want nil", op.Value)
		}
	}
}

func TestScanRangeBoundaries(t *testing.T) {
	m := &skipList{head: &node{}}
	m.writeNormalizedBatch(1, normalizeBatch([]KV{
		{Key: "", Type: OpPut, Value: "empty"},
		{Key: "a", Type: OpPut, Value: 1},
		{Key: "b", Type: OpPut, Value: 2},
		{Key: "ba", Type: OpPut, Value: 3},
		{Key: "c", Type: OpPut, Value: 4},
		{Key: "z", Type: OpPut, Value: 5},
	}))

	tests := []struct {
		name       string
		start, end string
		wantKeys   []string
	}{
		{name: "full", start: "", end: "\xff", wantKeys: []string{"", "a", "b", "ba", "c", "z"}},
		{name: "inclusive start exclusive end", start: "b", end: "c", wantKeys: []string{"b", "ba"}},
		{name: "exact single key", start: "a", end: "b", wantKeys: []string{"a"}},
		{name: "empty key at start", start: "", end: "a", wantKeys: []string{""}},
		{name: "missing start", start: "aa", end: "c", wantKeys: []string{"b", "ba"}},
		{name: "end excludes", start: "c", end: "c", wantKeys: nil},
		{name: "inverted range", start: "z", end: "a", wantKeys: nil},
		{name: "no keys", start: "d", end: "y", wantKeys: nil},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			got := m.Scan(tc.start, WithEnd(tc.end))
			var keys []string
			for _, k := range tc.wantKeys {
				if _, ok := got[k]; ok {
					keys = append(keys, k)
				}
			}
			if !reflect.DeepEqual(keys, tc.wantKeys) || len(got) != len(tc.wantKeys) {
				t.Fatalf("Scan(%q,%q) keys = %v (len map %d), want %v", tc.start, tc.end, keys, len(got), tc.wantKeys)
			}
			for k := range got {
				if k < tc.start || k >= tc.end {
					t.Fatalf("Scan(%q,%q) returned out-of-range key %q", tc.start, tc.end, k)
				}
			}
		})
	}

	unbounded := m.Scan("b")
	wantUnbounded := []string{"b", "ba", "c", "z"}
	if len(unbounded) != len(wantUnbounded) {
		t.Fatalf("Scan(\"b\") keys = %d, want %d", len(unbounded), len(wantUnbounded))
	}
	for _, k := range wantUnbounded {
		if _, ok := unbounded[k]; !ok {
			t.Fatalf("Scan(\"b\") missing key %q", k)
		}
	}
}

func TestScanFromMiddleKey(t *testing.T) {
	m := &skipList{head: &node{}}
	const total = 2000
	for start := 0; start < total; start += 100 {
		batch := make([]KV, 0, 100)
		for j := start; j < start+100 && j < total; j++ {
			batch = append(batch, KV{Key: fmt.Sprintf("k-%05d", j), Type: OpPut, Value: j})
		}
		m.writeNormalizedBatch(uint64(start/100+1), normalizeBatch(batch))
	}
	m.writeNormalizedBatch(21, normalizeBatch([]KV{{Key: "k-01234", Type: OpPut, Value: "updated"}}))
	m.writeNormalizedBatch(22, normalizeBatch([]KV{{Key: "k-01234", Type: OpDelete}}))

	got := m.Scan("k-01230", WithEnd("k-01250"))
	if len(got) != 20 {
		t.Fatalf("Scan middle range keys = %d, want 20", len(got))
	}
	for j := 1230; j < 1250; j++ {
		key := fmt.Sprintf("k-%05d", j)
		ops := got[key]
		if j == 1234 {
			if len(ops) != 3 || ops[0].Type != OpDelete || ops[1].Value != "updated" || ops[2].Value != 1234 {
				t.Fatalf("%s ops = %#v", key, ops)
			}
			if ops[0].Version <= ops[1].Version || ops[1].Version <= ops[2].Version {
				t.Fatalf("%s versions not descending: %#v", key, ops)
			}
			continue
		}
		if len(ops) != 1 || ops[0].Type != OpPut || ops[0].Value != j {
			t.Fatalf("%s ops = %#v", key, ops)
		}
	}

	missingStart := m.Scan("k-01234x", WithEnd("k-01240"))
	if len(missingStart) != 5 {
		t.Fatalf("Scan between keys = %d keys, want 5", len(missingStart))
	}
	for j := 1235; j < 1240; j++ {
		key := fmt.Sprintf("k-%05d", j)
		if _, ok := missingStart[key]; !ok {
			t.Fatalf("Scan between keys missing %q", key)
		}
	}
}

func TestScanVersionFilter(t *testing.T) {
	m := &skipList{head: &node{}}
	if got := m.Scan(""); len(got) != 0 {
		t.Fatalf("empty map scan = %v", got)
	}

	m.writeNormalizedBatch(1, normalizeBatch([]KV{
		{Key: "a", Type: OpPut, Value: "a1"},
		{Key: "a", Type: OpPut, Value: "a2"},
		{Key: "b", Type: OpPut, Value: "b1"},
	}))
	m.writeNormalizedBatch(2, normalizeBatch([]KV{
		{Key: "a", Type: OpDelete},
		{Key: "c", Type: OpPut, Value: "c1"},
	}))
	m.writeNormalizedBatch(3, normalizeBatch([]KV{
		{Key: "a", Type: OpPut, Value: "a3"},
		{Key: "d", Type: OpPut, Value: "d1"},
	}))

	if got := m.Scan("", WithVersionEnd(1)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: "a2"}},
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
	}) {
		t.Fatalf("version<=1 scan = %#v", got)
	}
	if got := m.Scan("", WithVersionEnd(2)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {
			{Version: 2, Type: OpDelete, Value: nil},
			{Version: 1, Type: OpPut, Value: "a2"},
		},
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
	}) {
		t.Fatalf("version<=2 scan = %#v", got)
	}
	if got := m.Scan("", WithVersionEnd(3)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {
			{Version: 3, Type: OpPut, Value: "a3"},
			{Version: 2, Type: OpDelete, Value: nil},
			{Version: 1, Type: OpPut, Value: "a2"},
		},
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
		"d": {{Version: 3, Type: OpPut, Value: "d1"}},
	}) {
		t.Fatalf("version<=3 scan = %#v", got)
	}
	if got := m.Scan("", WithVersionBegin(2)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {
			{Version: 3, Type: OpPut, Value: "a3"},
			{Version: 2, Type: OpDelete, Value: nil},
		},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
		"d": {{Version: 3, Type: OpPut, Value: "d1"}},
	}) {
		t.Fatalf("version>=2 scan = %#v", got)
	}
	if got := m.Scan("", WithVersionBegin(2), WithVersionEnd(2)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 2, Type: OpDelete, Value: nil}},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
	}) {
		t.Fatalf("2<=version<=2 scan = %#v", got)
	}
	if got := m.Scan("", WithVersionBegin(3), WithVersionEnd(-1)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 3, Type: OpPut, Value: "a3"}},
		"d": {{Version: 3, Type: OpPut, Value: "d1"}},
	}) {
		t.Fatalf("version>=3 unbounded end scan = %#v", got)
	}
	if got := m.Scan("", WithVersionBegin(4), WithVersionEnd(-1)); len(got) != 0 {
		t.Fatalf("version>=4 unbounded end scan = %#v", got)
	}
	if got := m.Scan("", WithVersionEnd(0)); len(got) != 0 {
		t.Fatalf("version<=0 scan = %#v", got)
	}
	if got := m.Scan("", WithVersionBegin(3), WithVersionEnd(2)); len(got) != 0 {
		t.Fatalf("inverted version range scan = %#v", got)
	}

	got := m.Scan("")
	if len(got) != 4 || len(got["a"]) != 3 || len(got["b"]) != 1 || len(got["c"]) != 1 || len(got["d"]) != 1 {
		t.Fatalf("default scan = %#v", got)
	}
	if other := m.Scan("", WithVersionEnd(-1)); !reflect.DeepEqual(other, got) {
		t.Fatalf("version end -1 scan = %#v, want %#v", other, got)
	}

	m.writeNormalizedBatch(4, normalizeBatch([]KV{{Key: "a", Type: OpPut, Value: "a4"}, {Key: "d", Type: OpPut, Value: "d2"}}))
	snapshot := m.Scan("", WithVersionEnd(3))
	if _, ok := snapshot["d"]; !ok || len(snapshot["d"]) != 1 || snapshot["d"][0].Value != "d1" {
		t.Fatalf("snapshot d ops = %#v", snapshot["d"])
	}
	if len(snapshot["a"]) != 3 {
		t.Fatalf("snapshot a ops = %#v", snapshot["a"])
	}
	full := m.Scan("")
	if len(full["a"]) != 4 || full["a"][0].Value != "a4" || len(full["d"]) != 2 || full["d"][0].Value != "d2" {
		t.Fatalf("full scan after new writes = %#v", full)
	}
}

func TestInterfaceValueTypes(t *testing.T) {
	type payload struct {
		Name string
		N    int
	}
	m := &skipList{head: &node{}}
	values := map[string]interface{}{
		"str":    "hello",
		"int":    42,
		"int64":  int64(1 << 40),
		"float":  3.14,
		"bool":   true,
		"nil":    nil,
		"bytes":  []byte{1, 2, 3},
		"slice":  []int{4, 5},
		"map":    map[string]int{"x": 1},
		"struct": payload{Name: "p", N: 7},
	}
	keys := []string{"str", "int", "int64", "float", "bool", "nil", "bytes", "slice", "map", "struct"}
	var batch []KV
	for _, k := range keys {
		batch = append(batch, KV{Key: k, Type: OpPut, Value: values[k]})
	}
	m.writeNormalizedBatch(1, normalizeBatch(batch))

	got := m.Scan("")
	for _, k := range keys {
		if len(got[k]) != 1 {
			t.Fatalf("key %q ops = %#v", k, got[k])
		}
		op := got[k][0]
		if op.Type != OpPut {
			t.Fatalf("key %q type = %v, want put", k, op.Type)
		}
		if op.Version != 1 {
			t.Fatalf("key %q version = %d, want 1", k, op.Version)
		}
		if !reflect.DeepEqual(op.Value, values[k]) {
			t.Fatalf("key %q value = %#v, want %#v", k, op.Value, values[k])
		}
	}
}

func TestNodeOrdering(t *testing.T) {
	m := &skipList{head: &node{}}
	m.writeNormalizedBatch(1, normalizeBatch([]KV{
		{Key: "m", Type: OpPut, Value: 1},
		{Key: "c", Type: OpPut, Value: 2},
		{Key: "z", Type: OpPut, Value: 3},
		{Key: "a", Type: OpPut, Value: 4},
		{Key: "q", Type: OpPut, Value: 5},
		{Key: "c", Type: OpPut, Value: 6},
	}))
	m.writeNormalizedBatch(2, normalizeBatch([]KV{
		{Key: "a", Type: OpPut, Value: 7},
		{Key: "m", Type: OpPut, Value: 8},
		{Key: "z", Type: OpDelete},
	}))

	nodes := make([]record, 0, m.size.Load())
	for n := m.head.next[0].Load(); n != nil; n = n.next[0].Load() {
		nodes = append(nodes, n.record)
	}
	if len(nodes) != 8 {
		t.Fatalf("node count = %d, want 8", len(nodes))
	}
	for i := 1; i < len(nodes); i++ {
		prev, cur := nodes[i-1], nodes[i]
		if prev.Key > cur.Key {
			t.Fatalf("keys not ascending: %q before %q", prev.Key, cur.Key)
		}
		if prev.Key == cur.Key && prev.Version <= cur.Version {
			t.Fatalf("same-key versions not descending: %d before %d for %q", prev.Version, cur.Version, prev.Key)
		}
	}
	for _, n := range nodes {
		if n.Type == OpDelete && n.Value != nil {
			t.Fatalf("delete node %q version %d has value %#v", n.Key, n.Version, n.Value)
		}
	}
	cOps := m.Scan("c", WithEnd("d"))["c"]
	if len(cOps) != 1 || cOps[0].Value != 6 || cOps[0].Version != 1 {
		t.Fatalf("c ops = %#v, want last-wins value 6 at version 1", cOps)
	}
}

func TestHeightForVariesWithinBatch(t *testing.T) {
	const version = 7
	if got := heightFor(version, "key"); got != heightFor(version, "key") {
		t.Fatalf("heightFor not deterministic: %d", got)
	}
	counts := make(map[int]int)
	for i := 0; i < 1000; i++ {
		h := heightFor(version, fmt.Sprintf("key-%04d", i))
		if h < 1 || h > maxHeight {
			t.Fatalf("heightFor out of range: %d", h)
		}
		counts[h]++
	}
	if len(counts) < 2 {
		t.Fatalf("heightFor produced single height within batch: %v", counts)
	}
	if counts[1] == 0 {
		t.Fatalf("heightFor produced no height 1: %v", counts)
	}
}

func TestConcurrentWriteScan(t *testing.T) {
	const iterations = 3
	for iter := 0; iter < iterations; iter++ {
		t.Run(fmt.Sprintf("iter-%d", iter), func(t *testing.T) {
			m := &skipList{head: &node{}}
			const (
				writers   = 8
				readers   = 4
				ownKeys   = 20
				rounds    = 6
				shared    = 5
				scanLoops = 120
			)
			var wg sync.WaitGroup
			errc := make(chan error, writers+readers)
			var dbVersion atomic.Uint64

			for w := 0; w < writers; w++ {
				wg.Add(1)
				go func(w int) {
					defer wg.Done()
					for r := 0; r < rounds; r++ {
						var batch []KV
						for j := 0; j < ownKeys; j++ {
							key := fmt.Sprintf("own-%02d-%02d", w, j)
							val := fmt.Sprintf("w%d-r%d-k%d", w, r, j)
							batch = append(batch, KV{Key: key, Type: OpPut, Value: val})
							if (r+j)%3 == 0 {
								batch = append(batch, KV{Key: key, Type: OpDelete})
							}
							batch = append(batch, KV{Key: key, Type: OpPut, Value: r*1000 + j})
						}
						for s := 0; s < shared; s++ {
							key := fmt.Sprintf("shared-%02d", s)
							if (w+r+s)%2 == 0 {
								batch = append(batch, KV{Key: key, Type: OpPut, Value: w*100 + r})
							} else {
								batch = append(batch, KV{Key: key, Type: OpDelete})
							}
						}
						m.writeNormalizedBatch(dbVersion.Add(1), normalizeBatch(batch))
					}
				}(w)
			}

			for rd := 0; rd < readers; rd++ {
				wg.Add(1)
				go func(rd int) {
					defer wg.Done()
					for i := 0; i < scanLoops; i++ {
						start := fmt.Sprintf("own-%02d", rd%writers)
						end := fmt.Sprintf("own-%02d\xff", (rd+2)%writers)
						if start >= end {
							start, end = "", "\xff"
						}
						var res map[string][]Op
						cutoff := uint64(i + 1)
						if i%3 == 0 {
							res = m.Scan(start, WithEnd(end), WithVersionEnd(int64(cutoff)))
						} else {
							res = m.Scan(start, WithEnd(end))
						}
						for k, ops := range res {
							if k < start || k >= end {
								errc <- fmt.Errorf("reader %d: key %q out of [%q,%q)", rd, k, start, end)
								return
							}
							if len(ops) == 0 {
								errc <- fmt.Errorf("reader %d: key %q has empty oplist", rd, k)
								return
							}
							for j, op := range ops {
								if op.Type != OpPut && op.Type != OpDelete {
									errc <- fmt.Errorf("reader %d: key %q invalid type %v", rd, k, op.Type)
									return
								}
								if op.Type == OpDelete && op.Value != nil {
									errc <- fmt.Errorf("reader %d: key %q delete op has value %#v", rd, k, op.Value)
									return
								}
								if j > 0 && ops[j-1].Version <= op.Version {
									errc <- fmt.Errorf("reader %d: key %q versions not descending: %d then %d", rd, k, ops[j-1].Version, op.Version)
									return
								}
								if i%3 == 0 && op.Version > cutoff {
									errc <- fmt.Errorf("reader %d: op version %d exceeds version %d", rd, op.Version, cutoff)
									return
								}
							}
						}
					}
				}(rd)
			}

			wg.Wait()
			close(errc)
			for err := range errc {
				t.Fatal(err)
			}

			if got := dbVersion.Load(); got != writers*rounds {
				t.Fatalf("version = %d, want %d", got, writers*rounds)
			}
			verifyBatchHistory(t, m, writers, rounds, ownKeys, shared)
		})
	}
}

func openTestDB(t *testing.T, cfg Config) (*db, DB) {
	t.Helper()
	d := NewDB(cfg)
	t.Cleanup(func() {
		if err := d.Close(); err != nil {
			t.Errorf("Close: %v", err)
		}
	})
	impl, ok := d.(*db)
	if !ok {
		t.Fatalf("NewDB returned %T, want *db", d)
	}
	return impl, d
}

func waitForState(t *testing.T, impl *db, desc string, match func(*dbState) bool) *dbState {
	t.Helper()
	deadline := time.Now().Add(2 * time.Second)
	for {
		st := impl.state.Load()
		if match(st) {
			return st
		}
		if time.Now().After(deadline) {
			t.Fatalf("timeout waiting for %s", desc)
		}
		time.Sleep(time.Millisecond)
	}
}

func hasSortedLists(st *dbState) bool {
	for _, lvl := range st.levels {
		if len(lvl.lists) > 0 {
			return true
		}
	}
	return false
}

func TestDBInitialState(t *testing.T) {
	impl, d := openTestDB(t, Config{})
	st := impl.state.Load()
	if len(st.readOnly) != 0 || hasSortedLists(st) {
		var listCount int
		for _, lvl := range st.levels {
			listCount += len(lvl.lists)
		}
		t.Fatalf("initial readOnly=%d sorted=%d, want 0", len(st.readOnly), listCount)
	}
	if len(st.levels) != defaultSortedListLevels {
		t.Fatalf("initial levels = %d, want %d", len(st.levels), defaultSortedListLevels)
	}
	if st.active == nil {
		t.Fatal("initial active skiplist missing")
	}
	if impl.maxActiveNodes != defaultMaxActiveNodes || impl.sortedListSize != defaultSortedListSize || impl.checkInterval != defaultCheckInterval {
		t.Fatalf("default config not applied: max=%d sorted=%d interval=%v", impl.maxActiveNodes, impl.sortedListSize, impl.checkInterval)
	}
	if got := d.Scan(""); len(got) != 0 {
		t.Fatalf("initial scan = %#v, want empty", got)
	}
	if err := d.Write([]KV{}); err != nil {
		t.Fatalf("Write(empty): %v", err)
	}
	if got := impl.dbVersion.Load(); got != 0 {
		t.Fatalf("version after empty write = %d, want 0", got)
	}
}

func TestDBAutoRotateIsolation(t *testing.T) {
	impl, d := openTestDB(t, Config{
		MaxActiveNodes: 3,
		SortedListSize: 4,
		CheckInterval:  time.Millisecond,
	})
	firstActive := impl.state.Load().active
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: "v1"},
		KV{Key: "b", Type: OpPut, Value: 1},
		KV{Key: "c", Type: OpPut, Value: 2},
	)
	st1 := waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return st.active != firstActive
	})
	if len(st1.readOnly) != 1 || st1.readOnly[0] != firstActive {
		t.Fatalf("after first rotate readOnly = %#v, want [%p]", st1.readOnly, firstActive)
	}
	if hasSortedLists(st1) {
		t.Fatalf("unexpected sorted lists after first rotate: %#v", st1.levels)
	}
	if got := firstActive.Scan(""); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: "v1"}},
		"b": {{Version: 1, Type: OpPut, Value: 1}},
		"c": {{Version: 1, Type: OpPut, Value: 2}},
	}) {
		t.Fatalf("first active snapshot = %#v", got)
	}

	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: "v2"},
		KV{Key: "d", Type: OpPut, Value: 3},
	)
	if got := firstActive.Scan(""); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: "v1"}},
		"b": {{Version: 1, Type: OpPut, Value: 1}},
		"c": {{Version: 1, Type: OpPut, Value: 2}},
	}) {
		t.Fatalf("old readOnly changed after new write = %#v", got)
	}
	if got := st1.active.Scan(""); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 2, Type: OpPut, Value: "v2"}},
		"d": {{Version: 2, Type: OpPut, Value: 3}},
	}) {
		t.Fatalf("new active scan = %#v", got)
	}
	if got := d.Scan("a"); !reflect.DeepEqual(got["a"], []Op{
		{Version: 2, Type: OpPut, Value: "v2"},
		{Version: 1, Type: OpPut, Value: "v1"},
	}) {
		t.Fatalf("merged scan a = %#v", got["a"])
	}
}

func TestDBCompactionReclaimsPutsBeforeDelete(t *testing.T) {
	impl, d := openTestDB(t, Config{
		MaxActiveNodes: 3,
		SortedListSize: 2,
		CheckInterval:  time.Millisecond,
	})
	active1 := impl.state.Load().active
	mustWrite(t, d,
		KV{Key: "k", Type: OpPut, Value: "v1"},
		KV{Key: "b", Type: OpPut, Value: 1},
		KV{Key: "c", Type: OpPut, Value: 2},
	)
	waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return st.active != active1
	})
	active2 := impl.state.Load().active
	mustWrite(t, d,
		KV{Key: "k", Type: OpDelete},
		KV{Key: "d", Type: OpPut, Value: 3},
		KV{Key: "e", Type: OpPut, Value: 4},
	)
	waitForState(t, impl, "second rotate", func(st *dbState) bool {
		return st.active != active2
	})
	st := waitForState(t, impl, "compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})
	for li, lvl := range st.levels {
		for i := 1; i < len(lvl.lists); i++ {
			prev, cur := lvl.lists[i-1], lvl.lists[i]
			if prev.records()[len(prev.records())-1].Key >= cur.records()[0].Key {
				t.Fatalf("level %d lists overlap: %q >= %q", li, prev.records()[len(prev.records())-1].Key, cur.records()[0].Key)
			}
		}
	}

	var lists []sortedList
	for _, lvl := range st.levels {
		lists = append(lists, lvl.lists...)
	}
	if len(lists) != 3 {
		t.Fatalf("sorted list count = %d, want 3", len(lists))
	}
	if len(st.levels[0].lists) != 1 || len(st.levels[1].lists) != 2 || len(st.levels[2].lists) != 0 {
		t.Fatalf("level list counts = %d/%d/%d, want 1/2/0", len(st.levels[0].lists), len(st.levels[1].lists), len(st.levels[2].lists))
	}
	var sawDelete bool
	for li, lvl := range st.levels {
		for i, list := range lvl.lists {
			if len(list.records()) == 0 || len(list.records()) > 2 {
				t.Fatalf("level %d sorted[%d] size = %d, want 1..2", li, i, len(list.records()))
			}
			if i < len(lvl.lists)-1 && len(list.records()) != 2 {
				t.Fatalf("level %d sorted[%d] size = %d, want fixed 2", li, i, len(list.records()))
			}
			for j, r := range list.records() {
				if r.Key == "k" {
					if r.Type != OpDelete || r.Value != nil {
						t.Fatalf("reclaimed k record = %#v", r)
					}
					sawDelete = true
				}
				if j > 0 {
					prev := list.records()[j-1]
					if prev.Key > r.Key || (prev.Key == r.Key && prev.Version <= r.Version) {
						t.Fatalf("level %d sorted[%d] not ordered: %#v then %#v", li, i, prev, r)
					}
				}
			}
		}
	}
	if !sawDelete {
		t.Fatal("compacted sorted lists missing k tombstone")
	}
	if got := d.Scan("k"); !reflect.DeepEqual(got, map[string][]Op{
		"k": {{Version: 2, Type: OpDelete, Value: nil}},
	}) {
		t.Fatalf("scan k after compaction = %#v", got)
	}
	if got := d.Scan("k", WithVersionEnd(1)); len(got) != 0 {
		t.Fatalf("reclaimed old k still visible: %#v", got)
	}
	full := d.Scan("")
	for _, key := range []string{"b", "c", "d", "e"} {
		if ops := full[key]; len(ops) != 1 || ops[0].Type != OpPut {
			t.Fatalf("%s ops after compaction = %#v", key, ops)
		}
	}
}

func TestDBCompactionPrunesDeeperLevels(t *testing.T) {
	impl, d := openTestDB(t, Config{
		SortedListSize:   2,
		SortedListLevels: 2,
		CheckInterval:    time.Hour,
	})
	level0 := level{lists: []sortedList{
		&memSortedList{data: []record{
			{Key: "a", Op: Op{Version: 4, Type: OpDelete}},
			{Key: "b", Op: Op{Version: 3, Type: OpPut, Value: 2}},
		}},
		&memSortedList{data: []record{
			{Key: "c", Op: Op{Version: 4, Type: OpPut, Value: 3}},
			{Key: "d", Op: Op{Version: 4, Type: OpPut, Value: 4}},
		}},
	}}
	level1 := level{lists: []sortedList{
		&memSortedList{data: []record{
			{Key: "a", Op: Op{Version: 1, Type: OpPut, Value: "v1"}},
		}},
		&memSortedList{data: []record{
			{Key: "c", Op: Op{Version: 2, Type: OpPut, Value: "old"}},
			{Key: "c", Op: Op{Version: 1, Type: OpPut, Value: "older"}},
		}},
	}}
	st := impl.state.Load()
	impl.state.Store(&dbState{
		active:   st.active,
		readOnly: []*skipList{&skipList{head: &node{}}, &skipList{head: &node{}}},
		levels:   []level{level0, level1},
	})
	impl.compact()
	st = impl.state.Load()
	if len(st.levels[0].lists) != 1 || len(st.levels[1].lists) == 0 {
		t.Fatalf("level list counts = %d/%d", len(st.levels[0].lists), len(st.levels[1].lists))
	}
	if got := d.Scan("a", WithEnd("b"), WithVersionEnd(1)); len(got) != 0 {
		t.Fatalf("reclaimed deeper a still visible: %#v", got)
	}
	if got := d.Scan("a", WithEnd("b")); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 4, Type: OpDelete, Value: nil}},
	}) {
		t.Fatalf("scan a after compaction = %#v", got)
	}
	if got := d.Scan(""); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 4, Type: OpDelete, Value: nil}},
		"b": {{Version: 3, Type: OpPut, Value: 2}},
		"c": {
			{Version: 4, Type: OpPut, Value: 3},
			{Version: 2, Type: OpPut, Value: "old"},
			{Version: 1, Type: OpPut, Value: "older"},
		},
		"d": {{Version: 4, Type: OpPut, Value: 4}},
	}) {
		t.Fatalf("full scan after compaction = %#v", got)
	}
}

func TestDBCompactionKeepsPutNewerThanTombstone(t *testing.T) {
	impl, d := openTestDB(t, Config{CheckInterval: time.Hour})
	old := &skipList{head: &node{}}
	old.writeNormalizedBatch(1, normalizeBatch([]KV{{Key: "k", Type: OpPut, Value: "v1"}}))
	deleted := &skipList{head: &node{}}
	deleted.writeNormalizedBatch(2, normalizeBatch([]KV{{Key: "k", Type: OpDelete}}))
	newer := &skipList{head: &node{}}
	newer.writeNormalizedBatch(3, normalizeBatch([]KV{{Key: "k", Type: OpPut, Value: "v3"}}))
	st := impl.state.Load()
	impl.state.Store(&dbState{
		active:   st.active,
		readOnly: []*skipList{old, deleted, newer},
		levels:   st.levels,
	})
	impl.compact()
	if got := d.Scan("k", WithVersionEnd(1)); len(got) != 0 {
		t.Fatalf("reclaimed old k still visible: %#v", got)
	}
	if got := d.Scan("k"); !reflect.DeepEqual(got, map[string][]Op{
		"k": {
			{Version: 3, Type: OpPut, Value: "v3"},
			{Version: 2, Type: OpDelete, Value: nil},
		},
	}) {
		t.Fatalf("scan k after compaction = %#v", got)
	}
}

func TestDBCompactionPicksLeastOverlappingList(t *testing.T) {
	impl, _ := openTestDB(t, Config{
		SortedListSize:   2,
		SortedListLevels: 2,
		CheckInterval:    time.Hour,
	})
	level0 := level{lists: []sortedList{
		&memSortedList{data: []record{
			{Key: "a", Op: Op{Version: 3, Type: OpPut, Value: 1}},
			{Key: "b", Op: Op{Version: 3, Type: OpPut, Value: 2}},
		}},
		&memSortedList{data: []record{
			{Key: "c", Op: Op{Version: 3, Type: OpPut, Value: 3}},
			{Key: "d", Op: Op{Version: 3, Type: OpPut, Value: 4}},
		}},
	}}
	level1 := level{lists: []sortedList{
		&memSortedList{data: []record{
			{Key: "a", Op: Op{Version: 2, Type: OpPut, Value: "old"}},
			{Key: "a", Op: Op{Version: 1, Type: OpPut, Value: "old"}},
		}},
		&memSortedList{data: []record{
			{Key: "c", Op: Op{Version: 2, Type: OpPut, Value: "old"}},
		}},
	}}
	st := impl.state.Load()
	impl.state.Store(&dbState{
		active:   st.active,
		readOnly: []*skipList{&skipList{head: &node{}}, &skipList{head: &node{}}},
		levels:   []level{level0, level1},
	})
	impl.compact()
	st = impl.state.Load()
	if len(st.levels[0].lists) != 1 || len(st.levels[0].lists[0].records()) != 2 ||
		st.levels[0].lists[0].records()[0].Key != "a" || st.levels[0].lists[0].records()[1].Key != "b" {
		t.Fatalf("level 0 after compaction = %#v", st.levels[0].lists)
	}
	if got := st.levels[1].Scan("c", WithEnd("e")); !reflect.DeepEqual(got, map[string][]Op{
		"c": {
			{Version: 3, Type: OpPut, Value: 3},
			{Version: 2, Type: OpPut, Value: "old"},
		},
		"d": {{Version: 3, Type: OpPut, Value: 4}},
	}) {
		t.Fatalf("level 1 range scan = %#v", got)
	}
}

func TestDBSortedListLevelsConfig(t *testing.T) {
	impl, d := openTestDB(t, Config{
		MaxActiveNodes:   2,
		SortedListSize:   2,
		SortedListLevels: 2,
		CheckInterval:    time.Millisecond,
	})
	if got := len(impl.state.Load().levels); got != 2 {
		t.Fatalf("levels = %d, want 2", got)
	}
	active1 := impl.state.Load().active
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: 1},
		KV{Key: "b", Type: OpPut, Value: 2},
	)
	waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return st.active != active1
	})
	active2 := impl.state.Load().active
	mustWrite(t, d,
		KV{Key: "c", Type: OpPut, Value: 3},
		KV{Key: "d", Type: OpPut, Value: 4},
	)
	waitForState(t, impl, "second rotate", func(st *dbState) bool {
		return st.active != active2
	})
	st := waitForState(t, impl, "compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})
	for li, lvl := range st.levels {
		for i := 1; i < len(lvl.lists); i++ {
			prev, cur := lvl.lists[i-1], lvl.lists[i]
			if prev.records()[len(prev.records())-1].Key >= cur.records()[0].Key {
				t.Fatalf("level %d lists overlap: %q >= %q", li, prev.records()[len(prev.records())-1].Key, cur.records()[0].Key)
			}
		}
	}
	if len(st.levels[0].lists) != 1 || len(st.levels[1].lists) != 1 {
		t.Fatalf("level list counts = %d/%d, want 1/1", len(st.levels[0].lists), len(st.levels[1].lists))
	}
	if got := st.levels[1].Scan("a", WithEnd("c")); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: 1}},
		"b": {{Version: 1, Type: OpPut, Value: 2}},
	}) {
		t.Fatalf("level 1 range scan = %#v", got)
	}
	if got := st.levels[0].Scan("c", WithEnd("e")); !reflect.DeepEqual(got, map[string][]Op{
		"c": {{Version: 2, Type: OpPut, Value: 3}},
		"d": {{Version: 2, Type: OpPut, Value: 4}},
	}) {
		t.Fatalf("level 0 range scan = %#v", got)
	}
	if got := d.Scan(""); len(got) != 4 {
		t.Fatalf("scan after level compaction = %#v", got)
	}
}

func TestDBMergeAndVersionFilter(t *testing.T) {
	impl, d := openTestDB(t, Config{
		MaxActiveNodes: 2,
		SortedListSize: 2,
		CheckInterval:  time.Millisecond,
	})
	active1 := impl.state.Load().active
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: "a1"},
		KV{Key: "b", Type: OpPut, Value: "b1"},
	)
	waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return st.active != active1
	})
	active2 := impl.state.Load().active
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: "a2"},
		KV{Key: "c", Type: OpPut, Value: "c1"},
	)
	waitForState(t, impl, "second rotate", func(st *dbState) bool {
		return st.active != active2
	})
	waitForState(t, impl, "compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: "a3"},
		KV{Key: "d", Type: OpPut, Value: "d1"},
	)

	if got := impl.dbVersion.Load(); got != 3 {
		t.Fatalf("version = %d, want 3", got)
	}
	if got := d.Scan("", WithVersionEnd(1)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: "a1"}},
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
	}) {
		t.Fatalf("version<=1 scan = %#v", got)
	}
	if got := d.Scan("", WithVersionEnd(2)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {
			{Version: 2, Type: OpPut, Value: "a2"},
			{Version: 1, Type: OpPut, Value: "a1"},
		},
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
	}) {
		t.Fatalf("version<=2 scan = %#v", got)
	}
	wantAll := map[string][]Op{
		"a": {
			{Version: 3, Type: OpPut, Value: "a3"},
			{Version: 2, Type: OpPut, Value: "a2"},
			{Version: 1, Type: OpPut, Value: "a1"},
		},
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
		"d": {{Version: 3, Type: OpPut, Value: "d1"}},
	}
	if got := d.Scan(""); !reflect.DeepEqual(got, wantAll) {
		t.Fatalf("full scan = %#v, want %#v", got, wantAll)
	}
	for k, ops := range d.Scan("") {
		for i := 1; i < len(ops); i++ {
			if ops[i-1].Version <= ops[i].Version {
				t.Fatalf("key %q ops not strictly descending at %d", k, i)
			}
		}
	}
	if got := d.Scan("", WithVersionBegin(2)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {
			{Version: 3, Type: OpPut, Value: "a3"},
			{Version: 2, Type: OpPut, Value: "a2"},
		},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
		"d": {{Version: 3, Type: OpPut, Value: "d1"}},
	}) {
		t.Fatalf("version>=2 scan = %#v", got)
	}
	if got := d.Scan("", WithVersionBegin(2), WithVersionEnd(2)); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 2, Type: OpPut, Value: "a2"}},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
	}) {
		t.Fatalf("2<=version<=2 scan = %#v", got)
	}
	if got := d.Scan("", WithVersionBegin(4), WithVersionEnd(-1)); len(got) != 0 {
		t.Fatalf("version>=4 scan = %#v, want empty", got)
	}
	if got := d.Scan("", WithVersionEnd(0)); len(got) != 0 {
		t.Fatalf("version<=0 scan = %#v, want empty", got)
	}
	if got := d.Scan("", WithVersionBegin(3), WithVersionEnd(2)); len(got) != 0 {
		t.Fatalf("inverted version scan = %#v, want empty", got)
	}
	if got := d.Scan("", WithEnd("")); len(got) != 0 {
		t.Fatalf("empty key range scan = %#v, want empty", got)
	}
	if got := d.Scan("b", WithEnd("d")); !reflect.DeepEqual(got, map[string][]Op{
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
		"c": {{Version: 2, Type: OpPut, Value: "c1"}},
	}) {
		t.Fatalf("range scan = %#v", got)
	}
	if got := d.Scan("aa", WithEnd("c")); !reflect.DeepEqual(got, map[string][]Op{
		"b": {{Version: 1, Type: OpPut, Value: "b1"}},
	}) {
		t.Fatalf("missing start scan = %#v", got)
	}

	snapshot := d.Scan("", WithVersionEnd(3))
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: "a4"},
		KV{Key: "d", Type: OpPut, Value: "d2"},
	)
	if got := d.Scan("", WithVersionEnd(3)); !reflect.DeepEqual(got, snapshot) {
		t.Fatalf("old version snapshot changed: %#v, want %#v", got, snapshot)
	}
	full := d.Scan("")
	if len(full["a"]) != 4 || full["a"][0].Value != "a4" || len(full["d"]) != 2 || full["d"][0].Value != "d2" {
		t.Fatalf("full scan after new write = %#v", full)
	}
}

func TestMemorySortedListsDoNotPersist(t *testing.T) {
	impl, d := openTestDB(t, Config{
		MaxActiveNodes: 1,
		SortedListSize: 2,
		CheckInterval:  time.Millisecond,
	})
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: 1},
		KV{Key: "b", Type: OpPut, Value: 2},
	)
	waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return len(st.readOnly) == 1
	})
	mustWrite(t, d,
		KV{Key: "c", Type: OpPut, Value: 3},
		KV{Key: "d", Type: OpPut, Value: 4},
	)
	st := waitForState(t, impl, "compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})
	for _, lvl := range st.levels {
		for _, list := range lvl.lists {
			if _, ok := list.(*memSortedList); !ok {
				t.Fatalf("sorted list = %T, want *memSortedList", list)
			}
		}
	}
}

func TestFileSortedListsRecoverCompactedSnapshot(t *testing.T) {
	dir := t.TempDir()
	cfg := Config{
		MaxActiveNodes:   1,
		SortedListSize:   2,
		SortedListLevels: 2,
		CheckInterval:    time.Millisecond,
		Dir:              dir,
	}
	impl, d := openTestDB(t, cfg)
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: 1},
		KV{Key: "b", Type: OpPut, Value: 2},
	)
	waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return len(st.readOnly) == 1
	})
	mustWrite(t, d,
		KV{Key: "c", Type: OpPut, Value: 3},
		KV{Key: "d", Type: OpPut, Value: 4},
	)
	st := waitForState(t, impl, "compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})
	for _, lvl := range st.levels {
		for _, list := range lvl.lists {
			if _, ok := list.(*fileSortedList); !ok {
				t.Fatalf("sorted list = %T, want *fileSortedList", list)
			}
		}
	}
	if ops := d.Scan("a")["a"]; !reflect.DeepEqual(ops, []Op{{Version: 1, Type: OpPut, Value: 1}}) {
		t.Fatalf("scan a before close = %#v", ops)
	}
	if err := d.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}

	reopened, d2 := openTestDB(t, Config{
		SortedListSize: 2,
		CheckInterval:  time.Hour,
		Dir:            dir,
	})
	reopenedState := reopened.state.Load()
	if len(reopenedState.levels) != defaultSortedListLevels {
		t.Fatalf("reopened levels = %d, want %d", len(reopenedState.levels), defaultSortedListLevels)
	}
	if len(reopenedState.levels[0].lists) == 0 && len(reopenedState.levels[1].lists) == 0 {
		t.Fatal("no sorted lists recovered")
	}
	if got := d2.Scan(""); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: 1}},
		"b": {{Version: 1, Type: OpPut, Value: 2}},
		"c": {{Version: 2, Type: OpPut, Value: 3}},
		"d": {{Version: 2, Type: OpPut, Value: 4}},
	}) {
		t.Fatalf("recovered scan = %#v", got)
	}
	mustWrite(t, d2, KV{Key: "e", Type: OpPut, Value: 5})
	if ops := d2.Scan("e")["e"]; len(ops) != 1 || ops[0].Version != 3 {
		t.Fatalf("scan e after reopen = %#v", ops)
	}
	if err := d2.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}

	reopened, d3 := openTestDB(t, Config{
		SortedListSize:   2,
		SortedListLevels: 1,
		CheckInterval:    time.Hour,
		Dir:              dir,
	})
	if got := len(reopened.state.Load().levels); got != 2 {
		t.Fatalf("reopened levels = %d, want 2", got)
	}
	if got := d3.Scan(""); !reflect.DeepEqual(got, map[string][]Op{
		"a": {{Version: 1, Type: OpPut, Value: 1}},
		"b": {{Version: 1, Type: OpPut, Value: 2}},
		"c": {{Version: 2, Type: OpPut, Value: 3}},
		"d": {{Version: 2, Type: OpPut, Value: 4}},
	}) {
		t.Fatalf("second recovered scan = %#v", got)
	}
	if err := d3.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}
}

func TestFileSortedListsReclaimObsoleteFiles(t *testing.T) {
	dir := t.TempDir()
	cfg := Config{
		MaxActiveNodes: 1,
		SortedListSize: 2,
		CheckInterval:  time.Millisecond,
		Dir:            dir,
	}
	impl, d := openTestDB(t, cfg)
	mustWrite(t, d,
		KV{Key: "a", Type: OpPut, Value: 1},
		KV{Key: "b", Type: OpPut, Value: 2},
	)
	waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return len(st.readOnly) == 1
	})
	mustWrite(t, d,
		KV{Key: "c", Type: OpPut, Value: 3},
		KV{Key: "d", Type: OpPut, Value: 4},
	)
	waitForState(t, impl, "first compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})
	mustWrite(t, d,
		KV{Key: "e", Type: OpPut, Value: 5},
		KV{Key: "f", Type: OpPut, Value: 6},
	)
	waitForState(t, impl, "second rotate", func(st *dbState) bool {
		return len(st.readOnly) == 1
	})
	mustWrite(t, d,
		KV{Key: "g", Type: OpPut, Value: 7},
		KV{Key: "h", Type: OpPut, Value: 8},
	)
	waitForState(t, impl, "second compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})

	expected := make(map[string]bool)
	for _, lvl := range impl.state.Load().levels {
		for _, list := range lvl.lists {
			file, ok := list.(*fileSortedList)
			if !ok {
				t.Fatalf("sorted list = %T, want *fileSortedList", list)
			}
			expected[filepath.Base(file.path)] = true
		}
	}
	if len(expected) == 0 {
		t.Fatal("no active list files")
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		t.Fatal(err)
	}
	actual := make(map[string]bool)
	for _, entry := range entries {
		name := entry.Name()
		if strings.HasPrefix(name, "list-") && strings.HasSuffix(name, ".dat") {
			actual[name] = true
		}
	}
	if !reflect.DeepEqual(actual, expected) {
		t.Fatalf("disk list files = %#v, want %#v", actual, expected)
	}

	orphan := filepath.Join(dir, "list-999999.dat")
	if err := os.WriteFile(orphan, []byte("orphan"), 0o644); err != nil {
		t.Fatal(err)
	}
	temp := filepath.Join(dir, manifestTempName)
	if err := os.WriteFile(temp, []byte("partial"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := d.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}

	_, d2 := openTestDB(t, Config{
		SortedListSize: 2,
		CheckInterval:  time.Hour,
		Dir:            dir,
	})
	for _, path := range []string{orphan, temp} {
		if _, err := os.Stat(path); !os.IsNotExist(err) {
			t.Fatalf("%s still exists after reopen: %v", path, err)
		}
	}
	full := d2.Scan("")
	if len(full) != 8 {
		t.Fatalf("recovered keys = %d, want 8", len(full))
	}
	if ops := full["h"]; !reflect.DeepEqual(ops, []Op{{Version: 4, Type: OpPut, Value: 8}}) {
		t.Fatalf("recovered h = %#v", ops)
	}
}

func TestFileModeValueTypesAndValidation(t *testing.T) {
	dir := t.TempDir()
	cfg := Config{
		MaxActiveNodes: 1,
		SortedListSize: 16,
		CheckInterval:  time.Millisecond,
		Dir:            dir,
	}
	impl, d := openTestDB(t, cfg)
	type namedInt int
	for _, bad := range []interface{}{namedInt(1), []int{1}, map[string]int{"x": 1}, struct{}{}} {
		if err := d.Write([]KV{{Key: "bad", Type: OpPut, Value: bad}}); err == nil {
			t.Fatalf("write with %T succeeded", bad)
		}
	}
	if got := d.Scan("bad"); len(got) != 0 {
		t.Fatalf("scan bad = %#v", got)
	}
	mustWrite(t, d,
		KV{Key: "bool", Type: OpPut, Value: true},
		KV{Key: "int", Type: OpPut, Value: -7},
		KV{Key: "uintptr", Type: OpPut, Value: uintptr(9)},
		KV{Key: "float", Type: OpPut, Value: 3.5},
		KV{Key: "complex", Type: OpPut, Value: complex(1, 2)},
		KV{Key: "string", Type: OpPut, Value: "v"},
		KV{Key: "bytes", Type: OpPut, Value: []byte{1, 2}},
		KV{Key: "nil", Type: OpPut, Value: nil},
		KV{Key: "deleted", Type: OpDelete, Value: map[string]int{"ignored": 1}},
		KV{Key: "override", Type: OpPut, Value: map[string]int{"ignored": 1}},
		KV{Key: "override", Type: OpPut, Value: 11},
	)
	if ops := d.Scan("bool")["bool"]; len(ops) != 1 || ops[0].Version != 1 {
		t.Fatalf("bool before compaction = %#v", ops)
	}
	waitForState(t, impl, "first rotate", func(st *dbState) bool {
		return len(st.readOnly) == 1
	})
	mustWrite(t, d, KV{Key: "z", Type: OpPut, Value: "z"})
	waitForState(t, impl, "compaction", func(st *dbState) bool {
		return hasSortedLists(st) && len(st.readOnly) == 0
	})
	if err := d.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}

	_, d2 := openTestDB(t, Config{
		SortedListSize: 16,
		CheckInterval:  time.Hour,
		Dir:            dir,
	})
	want := map[string]Op{
		"bool":     {Version: 1, Type: OpPut, Value: true},
		"int":      {Version: 1, Type: OpPut, Value: -7},
		"uintptr":  {Version: 1, Type: OpPut, Value: uintptr(9)},
		"float":    {Version: 1, Type: OpPut, Value: 3.5},
		"complex":  {Version: 1, Type: OpPut, Value: complex(1, 2)},
		"string":   {Version: 1, Type: OpPut, Value: "v"},
		"bytes":    {Version: 1, Type: OpPut, Value: []byte{1, 2}},
		"nil":      {Version: 1, Type: OpPut, Value: nil},
		"deleted":  {Version: 1, Type: OpDelete, Value: nil},
		"override": {Version: 1, Type: OpPut, Value: 11},
		"z":        {Version: 2, Type: OpPut, Value: "z"},
	}
	got := d2.Scan("")
	if len(got) != len(want) {
		t.Fatalf("recovered keys = %d, want %d: %#v", len(got), len(want), got)
	}
	for k, wantOp := range want {
		if ops := got[k]; len(ops) != 1 || !reflect.DeepEqual(ops[0], wantOp) {
			t.Fatalf("recovered %q = %#v, want %#v", k, ops, wantOp)
		}
	}
	if err := d2.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}
}

func TestFileOpenRejectsMalformedListName(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "list-bad.dat"), []byte("x"), 0o644); err != nil {
		t.Fatal(err)
	}
	_, d := openTestDB(t, Config{CheckInterval: time.Hour, Dir: dir})
	if err := d.Write([]KV{{Key: "a", Type: OpPut, Value: 1}}); err == nil {
		t.Fatal("Write succeeded with malformed list file")
	}
}

func TestDBClose(t *testing.T) {
	d := NewDB(Config{})
	if err := d.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}
	if err := d.Close(); err != nil {
		t.Fatalf("second Close: %v", err)
	}
	if err := d.Write([]KV{{Key: "a", Type: OpPut, Value: 1}}); err != errClosed {
		t.Fatalf("Write after Close error = %v, want %v", err, errClosed)
	}
}

func TestDBConcurrentWriteScanMaintenance(t *testing.T) {
	const iterations = 2
	for iter := 0; iter < iterations; iter++ {
		t.Run(fmt.Sprintf("iter-%d", iter), func(t *testing.T) {
			impl, d := openTestDB(t, Config{
				MaxActiveNodes: 16,
				SortedListSize: 8,
				CheckInterval:  time.Millisecond,
			})
			const (
				writers   = 4
				readers   = 3
				ownKeys   = 8
				rounds    = 6
				shared    = 4
				scanLoops = 80
			)
			var wg sync.WaitGroup
			errc := make(chan error, writers+readers)

			for w := 0; w < writers; w++ {
				wg.Add(1)
				go func(w int) {
					defer wg.Done()
					for r := 0; r < rounds; r++ {
						var batch []KV
						for j := 0; j < ownKeys; j++ {
							key := fmt.Sprintf("own-%02d-%02d", w, j)
							batch = append(batch, KV{Key: key, Type: OpPut, Value: r*1000 + j})
						}
						for s := 0; s < shared; s++ {
							key := fmt.Sprintf("shared-%02d", s)
							batch = append(batch, KV{Key: key, Type: OpPut, Value: w*100 + r})
						}
						if err := d.Write(batch); err != nil {
							errc <- fmt.Errorf("writer %d: %w", w, err)
							return
						}
						time.Sleep(time.Millisecond)
					}
				}(w)
			}

			for rd := 0; rd < readers; rd++ {
				wg.Add(1)
				go func(rd int) {
					defer wg.Done()
					for i := 0; i < scanLoops; i++ {
						start := fmt.Sprintf("own-%02d", rd%writers)
						end := fmt.Sprintf("own-%02d\xff", (rd+2)%writers)
						if start >= end {
							start, end = "", "\xff"
						}
						var res map[string][]Op
						cutoff := uint64(i%((writers*rounds)+1) + 1)
						filtered := i%3 == 0
						if filtered {
							res = d.Scan(start, WithEnd(end), WithVersionBegin(1), WithVersionEnd(int64(cutoff)))
						} else {
							res = d.Scan(start, WithEnd(end))
						}
						for k, ops := range res {
							if k < start || k >= end {
								errc <- fmt.Errorf("reader %d: key %q out of [%q,%q)", rd, k, start, end)
								return
							}
							if len(ops) == 0 {
								errc <- fmt.Errorf("reader %d: key %q has empty oplist", rd, k)
								return
							}
							for j, op := range ops {
								if op.Type != OpPut {
									errc <- fmt.Errorf("reader %d: key %q invalid type %v", rd, k, op.Type)
									return
								}
								if op.Version == 0 {
									errc <- fmt.Errorf("reader %d: key %q op version 0", rd, k)
									return
								}
								if j > 0 && ops[j-1].Version <= op.Version {
									errc <- fmt.Errorf("reader %d: key %q versions not descending: %d then %d", rd, k, ops[j-1].Version, op.Version)
									return
								}
								if filtered && op.Version > cutoff {
									errc <- fmt.Errorf("reader %d: op version %d exceeds version %d", rd, op.Version, cutoff)
									return
								}
							}
						}
					}
				}(rd)
			}

			wg.Wait()
			close(errc)
			for err := range errc {
				t.Fatal(err)
			}

			waitForState(t, impl, "maintenance", func(st *dbState) bool {
				return hasSortedLists(st) && len(st.readOnly) <= 1
			})
			if got := impl.dbVersion.Load(); got != writers*rounds {
				t.Fatalf("version = %d, want %d", got, writers*rounds)
			}
			st := impl.state.Load()
			for li, lvl := range st.levels {
				for i := 1; i < len(lvl.lists); i++ {
					prev, cur := lvl.lists[i-1], lvl.lists[i]
					if prev.records()[len(prev.records())-1].Key >= cur.records()[0].Key {
						t.Fatalf("level %d lists overlap: %q >= %q", li, prev.records()[len(prev.records())-1].Key, cur.records()[0].Key)
					}
				}
			}
			var all []sortedList
			for _, lvl := range st.levels {
				all = append(all, lvl.lists...)
			}
			for _, list := range all {
				if len(list.records()) == 0 {
					t.Fatalf("sorted list size = %d, want 1..%d unless single key", len(list.records()), impl.sortedListSize)
				}
				if len(list.records()) > impl.sortedListSize {
					same := true
					for _, r := range list.records()[1:] {
						if r.Key != list.records()[0].Key {
							same = false
							break
						}
					}
					if !same {
						t.Fatalf("sorted list size = %d, want 1..%d unless single key", len(list.records()), impl.sortedListSize)
					}
				}
			}

			verifyBatchHistory(t, d, writers, rounds, ownKeys, shared)
		})
	}
}
