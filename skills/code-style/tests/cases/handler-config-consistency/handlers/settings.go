package handlers

import (
	"encoding/json"
	"net/http"
	"sync"

	"example.com/service/config"
)

var getSettingsConfig = sync.OnceValue(config.Get)

func HandleSettings(w http.ResponseWriter, r *http.Request) {
	cfg := getSettingsConfig()
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"region":      cfg.Region,
		"cache_ttl_s": cfg.CacheTTLSeconds,
	})
}
