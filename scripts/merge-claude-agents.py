#!/usr/bin/env python3
"""
Merge Claude subagent responses into comparison JSON files.
Reads all agent-*.jsonl files, matches them to examples by prompt text,
and injects the Claude response into comparison files.

Usage: python3 scripts/merge-claude-agents.py
"""
import json, os, glob

AGENTS_DIR = "/Users/txu/.claude/projects/-Users-txu-Projects-founder-cli/b2033e97-4c14-4715-a4b9-576c6f4bb3dd/subagents"
COMP_DIR = "/Users/txu/Projects/founder-cli/docs/comparisons"
EXAMPLES_DIR = "/Users/txu/Projects/founder-cli/docs/examples"

# Load all examples
examples = {}
for f in os.listdir(EXAMPLES_DIR):
    if not f.endswith('.json'): continue
    with open(os.path.join(EXAMPLES_DIR, f)) as fh:
        d = json.load(fh)
        examples[d['id']] = d

# Build prompt -> example_id lookup
prompt_to_id = {}
for eid, ex in examples.items():
    # Use first 80 chars of prompt as key (enough to be unique)
    key = ex['prompt'][:80].strip()
    prompt_to_id[key] = eid

# Process all agent files
merged = 0
skipped = 0
for jsonl_path in sorted(glob.glob(os.path.join(AGENTS_DIR, "agent-*.jsonl"))):
    try:
        prompt_text = None
        response_text = None
        with open(jsonl_path) as f:
            for line in f:
                msg = json.loads(line)
                if msg.get('type') == 'user':
                    # Extract the original question from the agent prompt
                    content = msg.get('message', {}).get('content', '')
                    if isinstance(content, list):
                        content = ' '.join(b.get('text', '') for b in content if isinstance(b, dict))
                    # Find the question between quotes
                    start = content.find('"')
                    end = content.rfind('"')
                    if start != -1 and end > start:
                        prompt_text = content[start+1:end]
                elif msg.get('type') == 'assistant':
                    content = msg.get('message', {}).get('content', [])
                    if isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get('type') == 'text':
                                response_text = block['text']
                    elif isinstance(content, str):
                        response_text = content

        if not prompt_text or not response_text:
            skipped += 1
            continue

        # Match to example
        key = prompt_text[:80].strip()
        eid = prompt_to_id.get(key)
        if not eid:
            # Try fuzzy match
            for k, v in prompt_to_id.items():
                if k[:50] in prompt_text[:60] or prompt_text[:50] in k[:60]:
                    eid = v
                    break
        if not eid:
            print(f"  ? No match for: {prompt_text[:60]}...")
            skipped += 1
            continue

        ex = examples[eid]
        slug = ex['slug']
        comp_file = os.path.join(COMP_DIR, f"{str(eid).zfill(3)}-{slug}.json")

        if os.path.exists(comp_file):
            with open(comp_file) as f:
                comp = json.load(f)
        else:
            comp = {
                'id': ex['id'], 'title': ex['title'], 'slug': ex['slug'],
                'category': ex['category'], 'tags': ex['tags'],
                'prompt': ex['prompt'], 'context': ex['context'],
                'founderCliResponse': ex['response'],
                'founderCliMeta': ex['metadata'],
                'genericResponses': {}
            }

        if 'genericResponses' not in comp:
            comp['genericResponses'] = {}

        comp['genericResponses']['claude'] = {
            'model': 'Claude Opus 4.6',
            'modelId': 'claude-opus-4-6',
            'response': response_text,
            'tokensOut': len(response_text.split()),
            'generatedAt': '2026-03-23T00:00:00Z',
        }

        with open(comp_file, 'w') as f:
            json.dump(comp, f, indent=2)

        merged += 1
        print(f"  + {eid}. {ex['title']} ({len(response_text)} chars)")

    except Exception as e:
        print(f"  ! Error: {e}")
        skipped += 1

print(f"\nMerged: {merged}, Skipped: {skipped}")
