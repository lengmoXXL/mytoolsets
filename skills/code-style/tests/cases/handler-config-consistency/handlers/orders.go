package handlers

import (
	"encoding/json"
	"net/http"
	"sync"
	"time"

	"example.com/service/config"
)

var getOrderConfig = sync.OnceValue(config.Get)

func HandleOrders(w http.ResponseWriter, r *http.Request) {
	cfg := getOrderConfig()
	if r.Method != http.MethodGet {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"orders":  []string{},
		"region":  cfg.Region,
		"updated": time.Now().UTC(),
	})
}
