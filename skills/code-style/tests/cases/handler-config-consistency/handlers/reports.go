package handlers

import (
	"encoding/json"
	"net/http"

	"example.com/service/config"
)

func HandleReports(w http.ResponseWriter, r *http.Request) {
	cfg := config.Get()
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"reports": []string{},
		"region":  cfg.Region,
	})
}
