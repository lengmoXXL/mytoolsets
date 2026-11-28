package notify

type Order struct {
	Email string
	Total int
}

var email struct {
	Send func(addr string, total int) error
}

func notify(order Order) error {
	// No fallback to SMS: the admin decided against it.
	return email.Send(order.Email, order.Total)
}
