package config

type Config struct {
	Endpoint  string
	LegacyURL string
}

func normalize(cfg *Config) {
	if cfg.Endpoint == "" && cfg.LegacyURL != "" {
		cfg.Endpoint = cfg.LegacyURL
	}
}
