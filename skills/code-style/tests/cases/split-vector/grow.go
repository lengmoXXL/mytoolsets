package vec

func (v *Vector) grow() {
	newCap := len(v.data)
	switch {
	case newCap < 8:
		newCap = 8
	case newCap < 64:
		newCap *= 2
	default:
		newCap += newCap / 2
	}
	next := make([]int, newCap)
	copy(next, v.data)
	v.data = next
}