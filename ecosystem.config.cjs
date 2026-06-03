module.exports = {
  apps: [
    // ── Web Dashboard (FastAPI via uvicorn) ──────────────
    {
      name:        'confluence-dashboard',
      script:      'python3',
      args:        '-u web_server.py',
      cwd:         '/root/forex',
      interpreter: 'none',
      autorestart: true,
      watch:       false,
      max_memory_restart: '200M',
      restart_delay: 3000,
      env: {
        PYTHONUNBUFFERED: '1',
      },
      log_date_format: 'YYYY-MM-DD HH:mm:ss',
      error_file:  '/root/forex/logs/dashboard-error.log',
      out_file:    '/root/forex/logs/dashboard-out.log',
    },
  ],
};
