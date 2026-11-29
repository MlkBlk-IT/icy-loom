from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI()

@app.get("/health")
def read_health():
    return {"status": "ok"}

@app.get("/api/stats")
def read_stats():
    return {"stats": {"hits": 10, "misses": 5}}

@app.get("/stats")
def read_stats():
    return {"stats": {"hits": 10, "misses": 5}}

@app.get("/metrics")
def read_metrics():
    return {"metrics": {"hit_rate": 0.67}}

@app.get("/api/dashboard-stats")
def read_dashboard_stats():
    # Fetch real data from the admin API
    import urllib.request, json
    try:
        r = urllib.request.urlopen('http://127.0.0.1:8153/api/dashboard')
        data = r.read().decode()
        dash = json.loads(data)
        kpi = dash['kpi']
        registry = dash.get('registry', {})
        totals = registry.get('totals', {})
        
        # Build stats compatible with IcyCache dashboard format
        stats = {
            "total_entries": totals.get('tokens_paid', 0) + totals.get('tokens_saved', 0),
            "total_hits": kpi.get('hits', 0),
            "by_provider": {},
            "by_model": {}
        }
        
        # Add latency info from kpi if available
        if 'latency_p50' in kpi:
            stats['latency_p50'] = kpi['latency_p50']
        if 'cache_entries' in kpi:
            stats['cache_entries'] = kpi['cache_entries']
        if 'cache_hit_rate_pct' in kpi:
            stats['cache_hit_rate_pct'] = kpi['cache_hit_rate_pct']
        if 'semantic_enabled' in kpi:
            stats['semantic_enabled'] = kpi['semantic_enabled']
        if 'semantic_entries' in kpi:
            stats['semantic_entries'] = kpi['semantic_entries']
        
        return {"dashboard_stats": stats}
    except Exception as e:
        # Fallback mock data
        return {"dashboard_stats": {
            "total_entries": 0,
            "total_hits": 0,
            "cache_entries": 0,
            "cache_hit_rate_pct": 0.0,
            "semantic_enabled": False,
            "semantic_entries": 0
        }}