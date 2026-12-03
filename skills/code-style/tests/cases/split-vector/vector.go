package vec

type Vector struct {
	data []int
	n    int
}

func (v *Vector) Push(x int) {
	if v.n == len(v.data) {
		v.grow()
	}
	v.data[v.n] = x
	v.n++
}

func (v *Vector) Len() int { return v.n }

func (v *Vector) At(i int) int { return v.data[i] }