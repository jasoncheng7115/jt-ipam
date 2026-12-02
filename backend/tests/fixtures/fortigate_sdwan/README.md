# FortiGate SD-WAN samples

- `health_check.json`: copied verbatim from Fortinet's Administration Guide page "SLA monitoring using the REST API"
  (FortiOS 6.4 / 7.0, `GET /api/v2/monitor/virtual-wan/health-check`), including the ADVPN `child_intfs`.
- `sdwan_config.json`: **constructed**, not captured. Fortinet's public docs show `config system sdwan` only as CLI;
  the REST keys are the CLI setting names (`seq-num`, `health-check`, `priority-members`, `latency-threshold`…), and
  multi-value references are lists of `{"name": …}` / `{"seq-num": …}` as in every other FortiOS CMDB table.
  The interface names match the health-check sample; addresses are documentation ranges.

Not real hardware. When output from a real FortiGate is available, add it (de-identified) next to these.
