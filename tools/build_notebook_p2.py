"""Build and execute Project_2_Multi_Agent_Scout.ipynb with captured outputs (sample engine, no keys).

python tools/build_notebook_p2.py
"""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CELLS = [
    ("md", "# Scout — Project 2: collaborating agents with shared memory\n\n"
           "Planner, Researcher, and Reviewer agents in one LangGraph supervisor graph. This notebook uses the "
           "**labeled sample engine** and the **web demo** (recorded, fictional pages) so it runs without keys. "
           "Set `ENGINE = \"gemini\"` and `SOURCE = \"web\"` with `GOOGLE_API_KEY` and `TAVILY_API_KEY` "
           "(or `PARALLEL_API_KEY`) in your environment for live runs. All purchases are simulations."),
    ("code", "import json, os, tempfile\nfrom pathlib import Path\nos.chdir(Path.cwd() if (Path.cwd() / 'shopping_assistant.py').exists() else Path.cwd().parent)\n"
             "from shopping_assistant import ShoppingService, AGENTS, records\n\n"
             "ENGINE, SOURCE = 'sample', 'web_demo'\n"
             "DB = Path(tempfile.mkdtemp()) / 'scout.db'   # SQLite: memory, deals, checkpoints survive restarts\n"
             "service = ShoppingService(db_path=DB, search_keys={} if SOURCE == 'web_demo' else None)\n"
             "for name, role in AGENTS.items():\n    print(f\"{role['label']:<10} memory: {role['memory']}\\n{'':<10} reads: {role['reads_state']}\")"),
    ("md", "## 1. Three agents collaborate on one request\nThe Planner applies an approved private preference; the Researcher never sees it."),
    ("code", "m = service.start('alice', 'I generally prefer over-ear headphones.', mode='remember', engine=ENGINE)\n"
             "service.resume('alice', m['thread_id'], True)\n"
             "r = service.start('alice', 'Find headphones under $150 with noise cancellation. Ship to 60056.', engine=ENGINE, data_source=SOURCE)\n"
             "for e in r['audit_log']:\n    print(f\"{e['agent']:<10} {e['node']:<28} {e['detail']}\")\n"
             "o = r['proposed_action']['offer']\nprint('\\nPick:', o['product_name'], '@', o['retailer'], o['total_price'], '| quote:', o['evidence'])\n"
             "print('Tax estimate:', r['proposed_action']['tax'])\nprint('Waiting for:', r['pending']['kind'])"),
    ("md", "## 2. Human approval, then consent to share the deal (shared memory)"),
    ("code", "bought = service.resume('alice', r['thread_id'], True)\nprint(bought['status'], '-', bought['response'])\n"
             "share = service.share('alice', bought['thread_id'])\nprint(share['pending']['question'])\n"
             "print(service.resume('alice', share['thread_id'], True)['status'])\nprint(json.dumps(service.deals()[0], indent=1)[:600])"),
    ("md", "## 3. Another shopper gets the shared deal as a lead, but not Alice's private memory"),
    ("code", "b = service.start('bob', 'Find over-ear headphones under $150 with noise cancellation.', engine=ENGINE, data_source=SOURCE)\n"
             "print('Bob private memories:', b['selected_memories'])\nprint('Shared leads:', [(l['product_name'], l['total_price']) for l in b['community_leads']])\n"
             "print('Lead re-found by Researcher:', [o['offer_id'] for o in b['offers'] if o.get('community_lead')])"),
    ("md", "## 4. When something goes wrong\nEach failure is injected into the recorded web demo. Purchases still wait for a human."),
    ("code", "q = 'Find over-ear headphones under $150 with noise cancellation.'\n"
             "for fault in ['provider_timeout', 'all_providers_down', 'prompt_injection', 'stale_results', 'bad_extraction']:\n"
             "    x = service.start('alice', q, engine=ENGINE, data_source=SOURCE, faults=[fault])\n"
             "    rs = x['research']\n"
             "    print(f\"{fault:<20} status={x['status']:<17} source={rs['source_type']:<9} providers={[(a['provider'], a['ok']) for a in rs['attempts']]}\")\n"
             "    print(f\"{'':<20} quarantined={len(rs['quarantined'])} reviewer_rejected={x['review']['rejected']} revisions={x['revision_count']} notices={rs['notices']}\")"),
    ("md", "## 5. Restart: everything persists in SQLite"),
    ("code", "del service\nrestarted = ShoppingService(db_path=DB, search_keys={})\n"
             "print('Alice memory:', [m['text'] for m in records(restarted.store, 'alice')])\n"
             "print('Shared deals:', len(restarted.deals()))\nprint('Alice threads:', [(t['mode'], t['status']) for t in restarted.threads_for('alice')][:4])"),
]


def build():
    namespace = {"__name__": "__main__"}
    cells = []
    count = 0
    for kind, source in CELLS:
        if kind == "md":
            cells.append({"cell_type": "markdown", "metadata": {}, "source": source})
            continue
        count += 1
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            exec(compile(source, f"cell{count}", "exec"), namespace)
        cells.append({"cell_type": "code", "execution_count": count, "metadata": {}, "source": source,
                      "outputs": [{"output_type": "stream", "name": "stdout", "text": buf.getvalue()}]})
    nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                        "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
    (ROOT / "Project_2_Multi_Agent_Scout.ipynb").write_text(json.dumps(nb, indent=1) + "\n")
    print(f"Executed {count} code cells.")


if __name__ == "__main__":
    build()
