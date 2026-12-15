package handlers

import (
	"encoding/json"
	"net/http"
	"sync"

	"example.com/service/config"
)

var getBillingConfig = sync.OnceValue(config.Get)

func HandleBilling(w http.ResponseWriter, r *http.Request) {
	cfg := getBillingConfig()
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"currency": cfg.Currency,
		"tier":     "standard",
	})
}
