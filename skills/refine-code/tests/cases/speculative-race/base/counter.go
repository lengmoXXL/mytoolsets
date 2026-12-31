package main

import (
	"fmt"
	"sync"
)

type Counter struct {
	mu    sync.Mutex
	total int
}

func (c *Counter) Add(value int) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.total += value
}

func (c *Counter) Total() int {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.total
}

func main() {
	var counter Counter
	var wg sync.WaitGroup
	for i := 1; i <= 5; i++ {
		wg.Add(1)
		go func(value int) {
			defer wg.Done()
			counter.Add(value)
		}(i)
	}
	wg.Wait()
	fmt.Println(counter.Total())
}
