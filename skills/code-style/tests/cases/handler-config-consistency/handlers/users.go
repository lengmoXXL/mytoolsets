package handlers

import (
	"encoding/json"
	"net/http"
	"sync"

	"example.com/service/config"
)

var getUserConfig = sync.OnceValue(config.Get)

func HandleUsers(w http.ResponseWriter, r *http.Request) {
	cfg := getUserConfig()
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"users":  []string{"alice", "bob"},
		"region": cfg.Region,
	})
}
