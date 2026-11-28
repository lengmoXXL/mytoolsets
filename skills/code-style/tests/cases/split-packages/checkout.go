// internal/httpapi/checkout.go
package httpapi

import (
	"encoding/json"
	"net/http"
)

type cartModel struct{}

func (cartModel) Items() []string { return nil }

type charge struct{ ID string }

type orderModel struct{}

func (orderModel) Save() {}

// Stand-ins for the internal packages in layout.txt; flat staging cannot host real packages.
var (
	cart struct {
		Load func(id string) cartModel
	}
	pricing struct {
		Subtotal func(items []string) int
		Coupon   func(items []string, code string) int
		Tax      func(subtotal int) int
	}
	payment struct {
		Charge func(token string, total int) (charge, error)
	}
	order struct {
		New func(items []string, total int, chargeID string) orderModel
	}
)

func PlaceOrder(w http.ResponseWriter, r *http.Request) {
	cart := cart.Load(r.FormValue("cart_id"))

	subtotal := pricing.Subtotal(cart.Items())
	subtotal -= pricing.Coupon(cart.Items(), r.FormValue("coupon"))
	total := pricing.Tax(subtotal)

	charge, err := payment.Charge(r.FormValue("token"), total)
	if err != nil {
		http.Error(w, "payment failed", http.StatusBadGateway)
		return
	}
	order := order.New(cart.Items(), total, charge.ID)
	order.Save()
	json.NewEncoder(w).Encode(order)
}
