package server

import (
	"net/http"

	"example.com/service/handlers"
)

func NewMux() *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("/users", handlers.HandleUsers)
	mux.HandleFunc("/orders", handlers.HandleOrders)
	mux.HandleFunc("/billing", handlers.HandleBilling)
	mux.HandleFunc("/settings", handlers.HandleSettings)
	mux.HandleFunc("/reports", handlers.HandleReports)
	return mux
}
