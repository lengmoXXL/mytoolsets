package config

import (
	"encoding/json"
	"os"
	"sync"
)

type Config struct {
	Region          string `json:"region"`
	APIKey          string `json:"api_key"`
	Currency        string `json:"currency"`
	CacheTTLSeconds int    `json:"cache_ttl_seconds"`
}

type Manager struct {
	path string
}

func NewManager(path string) *Manager {
	if path == "" {
		path = "config.json"
	}
	return &Manager{path: path}
}

func (m *Manager) load() *Config {
	data, err := os.ReadFile(m.path)
	if err != nil {
		return &Config{}
	}
	var cfg Config
	if err := json.Unmarshal(data, &cfg); err != nil {
		return &Config{}
	}
	return &cfg
}

var defaultManager = NewManager("config.json")

var loadDefaultConfig = sync.OnceValue(defaultManager.load)

func Get() *Config {
	return loadDefaultConfig()
}
