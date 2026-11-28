package config

import "time"

type Config struct {
	Endpoint string
	Timeout  time.Duration
	Addr     string
}
