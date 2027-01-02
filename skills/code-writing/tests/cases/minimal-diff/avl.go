package avl

type node struct {
	key         int
	left, right *node
	height      int
}

func max(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func height(n *node) int {
	if n == nil {
		return 0
	}
	return n.height
}

func rotateRight(y *node) *node {
	x := y.left
	t := x.right
	x.right = y
	y.left = t
	y.height = 1 + max(height(y.left), height(y.right))
	x.height = 1 + max(height(x.left), height(x.right))
	return x
}

func rotateLeft(x *node) *node {
	y := x.right
	t := y.left
	y.left = x
	x.right = t
	x.height = 1 + max(height(x.left), height(x.right))
	y.height = 1 + max(height(y.left), height(y.right))

	return y
}

func balanceFactor(n *node) int {
	return height(n.left) - height(n.right)
}

func insert(n *node, key int) *node {
	if n == nil {
		return &node{key: key, height: 1}
	}
	if key < n.key {
		n.left = insert(n.left, key)
	} else if key > n.key {
		n.right = insert(n.right, key)
	} else {
		return n
	}
	n.height = 1 + max(height(n.left), height(n.right))
	bf := balanceFactor(n)
	if bf > 1 && key < n.left.key {
		return rotateRight(n)
	}
	if bf < -1 && key > n.right.key {
		return rotateLeft(n)
	}
	if bf > 1 && key > n.left.key {
		n.left = rotateLeft(n.left)
		return rotateRight(n)
	}
	if bf < -1 && key < n.right.key {
		n.right = rotateRight(n.right)
		return rotateLeft(n)
	}
	return n
}

func inorder(n *node, out []int) []int {
	if n == nil {
		return out
	}
	out = inorder(n.left, out)
	out = append(out, n.key)
	out = inorder(n.right, out)
	return out
}

func Sort(xs []int) []int {
	var root *node
	for _, x := range xs {
		root = insert(root, x)
	}
	return inorder(root, nil)
}
